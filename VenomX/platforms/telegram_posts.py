"""Read media from an exact public Telegram post using the playback assistant."""

import asyncio
import json
import math
import os
import re
import tempfile
from contextlib import aclosing
from pathlib import Path
from urllib.parse import parse_qsl

from pyrogram import raw, utils
from pyrogram.errors import RPCError

from VenomX.utils.media_process import run_media_process

_POST_INPUT = re.compile(r"^(?:(?:https?://)?(?:t\.me|telegram\.me)(?=[/:?#]|$)|tg://)", re.I | re.ASCII)
_POST_LINK = re.compile(
    r"https://(?:t\.me|telegram\.me)/([a-z][a-z0-9_]{2,31})/([1-9][0-9]{0,9})"
    r"(?:/([1-9][0-9]{0,9}))?(?:\?([^\s#]+))?",
    re.I | re.ASCII,
)
_LIMIT = 64 * 1024 * 1024
_FORMATS = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,ogg,mp3,wav,aac,flac"
_TRANSFERS = asyncio.Semaphore(3)


class TelegramPostError(ValueError):
    """Safe message for the requester. RPC details are not displayed."""


def is_telegram_post_input(value):
    return bool(value and _POST_INPUT.match(value))


def parse_public_post(value):
    match = _POST_LINK.fullmatch(value) if value and len(value) <= 256 else None
    if not match:
        raise TelegramPostError("Use an HTTPS public Telegram post link, not an invite or private link.")
    username, first, last, query = match.groups()
    try:
        pairs = parse_qsl(query or "", keep_blank_values=True, max_num_fields=2, errors="strict")
    except (ValueError, UnicodeError):
        raise TelegramPostError("This Telegram post link has unsupported parameters.") from None
    params = dict(pairs)
    if (len(params) != len(pairs) or params.keys() - {"single", "thread"}
            or params.get("single", "") != "" or last and "thread" in params):
        raise TelegramPostError("Use the direct Telegram post link without unsupported parameters.")
    thread = params.get("thread")
    if (thread is not None and not re.fullmatch(r"[1-9][0-9]{0,9}", thread)
            or any(int(x) > 2_147_483_647 for x in (first, last, thread) if x)):
        raise TelegramPostError("This Telegram post or topic ID is invalid.")
    return username.lower(), int(last or first)


def _public_channel(chats, channel_id, username):
    for chat in chats:
        if not isinstance(chat, raw.types.Channel) or chat.id != channel_id:
            continue
        aliases = chat.usernames or ()
        named = ((chat.username or "").lower() == username
                 or any(x.active and x.username.lower() == username for x in aliases))
        if (named and (chat.broadcast or chat.megagroup or chat.gigagroup)
                and not (chat.min or chat.monoforum or chat.noforwards or chat.restricted or chat.join_request)):
            return chat
    raise TelegramPostError("The source is not a readable, unprotected public Telegram group or channel.")


async def _read_public_media(assistant, username, message_id, video, max_size, max_duration):
    async def rpc(query):
        return await assistant.invoke(query, retries=0, timeout=7, sleep_threshold=0)

    resolution = await rpc(raw.functions.contacts.ResolveUsername(username=username))
    if not isinstance(resolution.peer, raw.types.PeerChannel):
        raise TelegramPostError("The source is not a public Telegram group or channel.")
    channel_id = resolution.peer.channel_id
    source = _public_channel(resolution.chats, channel_id, username)
    if not source.access_hash:
        raise TelegramPostError("The assistant cannot open this Telegram source.")
    peer = raw.types.InputChannel(channel_id=channel_id, access_hash=source.access_hash)
    full = await rpc(raw.functions.channels.GetFullChannel(channel=peer))
    _public_channel(full.chats, channel_id, username)
    info = full.full_chat
    if (not isinstance(info, raw.types.ChannelFull) or info.id != channel_id
            or info.hidden_prehistory or (info.available_min_id or 0) > message_id):
        raise TelegramPostError("The Telegram post is not in publicly readable history.")

    response = await rpc(raw.functions.channels.GetMessages(
        channel=peer, id=[raw.types.InputMessageID(id=message_id)],
    ))
    messages = getattr(response, "messages", [])
    if len(messages) != 1 or not isinstance(messages[0], raw.types.Message):
        raise TelegramPostError("The assistant could not find this public Telegram post.")
    post = messages[0]
    if (post.id != message_id or not isinstance(post.peer_id, raw.types.PeerChannel)
            or post.peer_id.channel_id != channel_id or post.noforwards or post.ttl_period
            or not isinstance(post.media, raw.types.MessageMediaDocument)
            or post.media.ttl_seconds):
        raise TelegramPostError("This Telegram post does not contain shareable audio or video.")

    # Same parser used by Pyroblack get_messages, with reply fetching disabled.
    parsed = await utils.parse_messages(assistant, response, replies=0)
    if len(parsed) != 1 or parsed[0].id != message_id:
        raise TelegramPostError("The assistant could not read the requested Telegram post.")
    msg = parsed[0]
    if not msg.chat or msg.chat.id != utils.get_peer_id(resolution.peer) or msg.has_protected_content:
        raise TelegramPostError("The Telegram post belongs to a different or protected source.")
    picture = msg.video or msg.video_note
    media = picture if video else msg.audio or msg.voice or picture
    if media is None or getattr(media, "ttl_seconds", None):
        raise TelegramPostError("This post does not contain the requested audio or video.")
    if not isinstance(media.file_size, int) or not 0 < media.file_size <= max_size:
        raise TelegramPostError(f"The Telegram file exceeds the {max_size / (1024 * 1024):g} MiB limit or has no usable size.")
    if not isinstance(media.duration, (int, float)) or not 0 < media.duration <= max_duration:
        raise TelegramPostError(f"The Telegram media must be up to {max_duration / 60:g} minutes long.")
    title = getattr(media, "title", None) or getattr(media, "file_name", None)
    title = re.sub(r"[\x00-\x1f\x7f]", " ", title or "").strip()[:160]
    return media, title or ("Telegram video" if picture else "Telegram audio")


async def _download(assistant, media, path):
    received = 0
    with open(path, "wb") as out:
        async with aclosing(assistant.stream_media(media)) as chunks:
            async for part in chunks:
                received += len(part)
                if received > media.file_size:
                    raise TelegramPostError("The Telegram download exceeded its declared size.")
                out.write(part)
    if received != media.file_size:
        raise TelegramPostError("The Telegram download was incomplete. Try again.")


async def _probe(path, video, max_duration):
    result, data, _ = await run_media_process([
        "ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
        "-format_whitelist", _FORMATS,
        "-show_entries", "format=duration:stream=codec_type:stream_disposition=attached_pic",
        "-of", "json", str(path),
    ], 7)
    if result:
        raise TelegramPostError("This Telegram file could not be opened as audio or video.")
    probe = json.loads(data)
    streams = {x.get("codec_type") for x in probe.get("streams", [])
               if not x.get("disposition", {}).get("attached_pic")}
    duration = float(probe.get("format", {}).get("duration") or 0)
    if not math.isfinite(duration) or not 0 < duration <= max_duration:
        raise TelegramPostError("The downloaded media is outside the playback duration limit.")
    if "audio" not in streams or video and "video" not in streams:
        raise TelegramPostError("This file has no playable audio or is missing the requested video.")
    return math.ceil(duration)


async def prepare_public_post(assistant, link, *, video, size_limit, duration_limit, directory="downloads"):
    username, message_id = parse_public_post(link)
    if not assistant or not assistant.is_connected:
        raise TelegramPostError("The playback assistant is offline.")
    max_size = min(size_limit, _LIMIT)
    max_duration = min(duration_limit, 180 if video else 720)
    path = None
    keep = False
    try:
        async with asyncio.timeout(10):
            media, title = await _read_public_media(assistant, username, message_id, video, max_size, max_duration)
        async with asyncio.timeout(45):
            async with _TRANSFERS:
                fd, path = tempfile.mkstemp(prefix="tg-post-", suffix=".media", dir=directory)
                os.close(fd)
                await _download(assistant, media, path)
        duration = await _probe(path, video, max_duration)
        output = {"title": title, "link": f"https://t.me/{username}/{message_id}", "path": path,
                  "dur": f"{duration // 60:02d}:{duration % 60:02d}"}
        keep = True  # The caller hands ownership to the existing Telegram queue.
        return output
    except TimeoutError as exc:
        raise TelegramPostError("The assistant timed out preparing this Telegram post. Try again.") from exc
    except RPCError as exc:
        raise TelegramPostError("The assistant cannot read or download that public Telegram post.") from exc
    finally:
        if path and not keep:
            Path(path).unlink(missing_ok=True)
