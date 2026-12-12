"""Offline tests for public-post replies and the pinned Pyroblack schemas."""
import ast
import asyncio
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from pyrogram import raw, utils

ROOT = Path(__file__).resolve().parents[1]
# Import only the relevant checked-in modules, not the live bot bootstrap.
for name in ("VenomX", "VenomX.platforms", "VenomX.utils"):
    pkg = types.ModuleType(name)
    pkg.__path__ = [str(ROOT.joinpath(*name.split(".")))]
    sys.modules.setdefault(name, pkg)
from VenomX.platforms import telegram_posts as posts

USERNAME = "fixture_media_qa"
POST = 80421
PEER = 919283
URL = f"https://t.me/{USERNAME}/{POST}"
MARKED = utils.get_peer_id(raw.types.PeerChannel(channel_id=PEER))
NS = types.SimpleNamespace


def channel(**changes):
    values = dict(id=PEER, title="Fixture channel", photo=raw.types.ChatPhotoEmpty(),
                  date=1, broadcast=True, access_hash=44, username=USERNAME)
    return raw.types.Channel(**(values | changes))


def full_info(**changes):
    values = dict(id=PEER, about="", read_inbox_max_id=0, read_outbox_max_id=0,
                  unread_count=0, chat_photo=raw.types.PhotoEmpty(id=0),
                  notify_settings=raw.types.PeerNotifySettings(), bot_info=[], pts=0)
    return raw.types.ChannelFull(**(values | changes))


def post(**changes):
    values = dict(id=POST, peer_id=raw.types.PeerChannel(channel_id=PEER), date=1, message="",
                  media=raw.types.MessageMediaDocument())
    return raw.types.Message(**(values | changes))


class FakeAssistant:
    is_connected = True

    def __init__(self):
        self.source = channel()
        self.live = self.source
        self.info = full_info()
        self.message = post()
        self.calls = []
        self.bytes = b"fixture"
        self.downloads = 0

    async def invoke(self, method, *, retries, timeout, sleep_threshold):
        assert retries == 0 and sleep_threshold == 0 and timeout == 7
        assert method.write()
        self.calls.append(type(method).__name__)
        if isinstance(method, raw.functions.contacts.ResolveUsername):
            assert method.username == USERNAME
            return NS(peer=raw.types.PeerChannel(channel_id=PEER), chats=[self.source])
        assert method.channel.channel_id == PEER
        if isinstance(method, raw.functions.channels.GetFullChannel):
            return NS(full_chat=self.info, chats=[self.live])
        assert isinstance(method, raw.functions.channels.GetMessages)
        assert len(method.id) == 1 and method.id[0].id == POST
        return NS(messages=[self.message])

    async def stream_media(self, media):
        self.downloads += 1
        middle = len(self.bytes) // 2
        yield self.bytes[:middle]
        yield self.bytes[middle:]


def parsed(*, audio=None, video=None, voice=None, chat_id=MARKED):
    return NS(id=POST, chat=NS(id=chat_id), has_protected_content=False,
              audio=audio, voice=voice, video=video, video_note=None)


def media(*, size=7, duration=1, **kwargs):
    return NS(file_size=size, duration=duration, **kwargs)


class PublicPostTests(unittest.IsolatedAsyncioTestCase):
    def test_link_parser_preserves_exact_public_post_and_rejects_ambiguous_links(self):
        self.assertEqual(posts.parse_public_post(URL.upper()), (USERNAME, POST))
        self.assertEqual(posts.parse_public_post(URL + "?single&thread=11"), (USERNAME, POST))
        self.assertEqual(posts.parse_public_post(f"https://t.me/{USERNAME}/11/{POST}"), (USERNAME, POST))
        for bad in (
            "https://t.me/c/91829/88", "https://t.me/+invite", URL + "?comment=92",
            URL + "?single&single", URL + "#fragment", URL.replace("t.me", "t.me:443"),
            URL.replace("t.me", "t.me.example.com"), URL.replace(str(POST), "2147483648"),
        ):
            with self.subTest(bad=bad), self.assertRaises(posts.TelegramPostError):
                posts.parse_public_post(bad)

    async def test_access_rechecks_channel_and_refuses_protected_or_hidden_history_before_post_read(self):
        for live, info in (
            (channel(username=None), full_info()), (channel(join_request=True), full_info()),
            (channel(restricted=True), full_info()), (channel(noforwards=True), full_info()),
            (channel(monoforum=True), full_info()), (channel(), full_info(hidden_prehistory=True)),
            (channel(), full_info(available_min_id=POST + 1)),
        ):
            tg = FakeAssistant()
            tg.live, tg.info = live, info
            with self.assertRaises(posts.TelegramPostError):
                await posts._read_public_media(tg, USERNAME, POST, False, 64, 720)
            self.assertEqual(tg.calls, ["ResolveUsername", "GetFullChannel"])
            self.assertEqual(tg.downloads, 0)

    async def test_protected_expiring_and_wrong_messages_never_get_parsed_or_downloaded(self):
        for msg in (post(noforwards=True), post(ttl_period=10), post(id=POST + 1),
                    post(media=raw.types.MessageMediaDocument(ttl_seconds=10)),
                    post(peer_id=raw.types.PeerChannel(channel_id=PEER + 1))):
            tg = FakeAssistant()
            tg.message = msg
            with patch.object(posts.utils, "parse_messages", side_effect=AssertionError("do not parse")):
                with self.assertRaises(posts.TelegramPostError):
                    await posts._read_public_media(tg, USERNAME, POST, False, 64, 720)
            self.assertEqual(tg.downloads, 0)

    async def test_audio_or_video_uses_exact_validated_media_and_checks_declared_limits(self):
        tg = FakeAssistant()
        audio, image = media(title="Fixture audio"), media(file_name="Fixture video")
        with patch.object(posts.utils, "parse_messages", return_value=[parsed(audio=audio, video=image)]) as parse:
            result, _ = await posts._read_public_media(tg, USERNAME, POST, False, 64, 720)
            self.assertIs(result, audio)
            self.assertEqual(parse.call_args.kwargs, {"replies": 0})
        with patch.object(posts.utils, "parse_messages", return_value=[parsed(video=image)]):
            result, _ = await posts._read_public_media(tg, USERNAME, POST, True, 64, 180)
            self.assertIs(result, image)
        with patch.object(posts.utils, "parse_messages", return_value=[parsed(audio=audio)]):
            with self.assertRaises(posts.TelegramPostError):
                await posts._read_public_media(tg, USERNAME, POST, True, 64, 180)
            with self.assertRaises(posts.TelegramPostError):
                await posts._read_public_media(tg, USERNAME, POST, False, 2, 720)

    async def test_read_download_and_real_ffprobe_for_both_modes(self):
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            fixture = directory / "fixture.mp4"
            subprocess.run(
                ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=size=96x64:rate=10",
                 "-f", "lavfi", "-i", "sine=frequency=440", "-t", "0.5", "-c:v", "mpeg4",
                 "-c:a", "aac", "-threads", "1", str(fixture)],
                check=True, timeout=10,
            )
            tg = FakeAssistant()
            tg.bytes = fixture.read_bytes()
            real = media(size=len(tg.bytes), duration=1, file_name="Fixture video")
            with patch.object(posts.utils, "parse_messages", return_value=[parsed(video=real)]):
                for video in (False, True):
                    details = await posts.prepare_public_post(tg, URL, video=video, size_limit=2**20,
                                                              duration_limit=720, directory=directory)
                    copied = Path(details["path"])
                    self.assertEqual(copied.read_bytes(), tg.bytes)
                    self.assertEqual(copied.stat().st_mode & 0o777, 0o600)
                    self.assertEqual(details["dur"], "00:01")
                    copied.unlink()
            self.assertEqual(tg.downloads, 2)

    async def test_partial_oversize_and_cancelled_download_remove_temp_files(self):
        with tempfile.TemporaryDirectory() as directory:
            tg = FakeAssistant()
            for size in (2, 10):
                with patch.object(posts.utils, "parse_messages", return_value=[parsed(audio=media(size=size))]):
                    with self.assertRaises(posts.TelegramPostError):
                        await posts.prepare_public_post(tg, URL, video=False, size_limit=64,
                                                        duration_limit=720, directory=directory)
                self.assertEqual(list(Path(directory).iterdir()), [])
            started = asyncio.Event()

            async def blocks(_media):
                yield b"x"
                started.set()
                await asyncio.Future()

            tg.stream_media = blocks
            with patch.object(posts.utils, "parse_messages", return_value=[parsed(audio=media())]):
                task = asyncio.create_task(posts.prepare_public_post(
                    tg, URL, video=False, size_limit=64, duration_limit=720, directory=directory))
                await asyncio.wait_for(started.wait(), timeout=2)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
            self.assertEqual(list(Path(directory).iterdir()), [])

    async def test_play_handler_hands_file_to_existing_telegram_queue_and_only_cleans_orphans(self):
        script = ROOT / "VenomX/plugins/play/play.py"
        tree = ast.parse(script.read_text())
        helper = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef)
                      and n.name == "_play_public_telegram")
        self.assertIn("telegram_post = is_telegram_post_input(url)", script.read_text())
        queue = {}
        calls = []
        retain = True

        async def gate(chat_id):
            return True

        async def assign(chat_id):
            self.assertEqual(chat_id, -46)
            return "selected-assistant"

        async def prepare(assistant, link, **kwargs):
            self.assertEqual((assistant, link), ("selected-assistant", URL))
            return dict(path=str(local), dur="00:09", title="Fixture")

        async def stream(*args, **kwargs):
            self.assertEqual(kwargs, {"video": True, "streamtype": "telegram", "forceplay": None})
            if retain:
                queue[-46] = [{"file": str(local)}]
            else:
                raise RuntimeError("prepare failed")
            calls.append("stream")

        async def delete():
            calls.append("delete")

        async def edit(text):
            calls.append(text)

        scope = dict(is_video_allowed=gate, get_assistant=assign, prepare_public_post=prepare, stream=stream,
                     config=NS(DURATION_LIMIT=720, TG_AUDIO_FILESIZE_LIMIT=64, TG_VIDEO_FILESIZE_LIMIT=64),
                     Path=Path, db=queue, TelegramPostError=posts.TelegramPostError,
                     LOGGER=lambda name: NS(warning=lambda *args: None), _PLAY_LOG="Play")
        exec(compile(ast.Module(body=[helper], type_ignores=[]), str(script), "exec"), scope)
        with tempfile.TemporaryDirectory() as work:
            local = Path(work) / "example.media"
            local.touch()
            msg = NS(chat=NS(id=-46), from_user=NS(id=9))
            note = NS(edit_text=edit, delete=delete)
            lang = dict(general_3="failed {}")
            await scope[helper.name](lang, note, msg, -46, True, URL, None, "Tester")
            self.assertTrue(local.exists())
            self.assertEqual(calls, ["stream", "delete"])
            retain = False
            queue.clear()
            await scope[helper.name](lang, note, msg, -46, True, URL, None, "Tester")
            self.assertFalse(local.exists())
            self.assertEqual(calls[-1], "failed RuntimeError")
