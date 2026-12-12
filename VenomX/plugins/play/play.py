
# All rights reserved.
#

import asyncio
import random
import re
import string
import time as _time

from pathlib import Path

from pyrogram import filters
from pyrogram.errors import ChatWriteForbidden
from pyrogram.types import Message

import config
from config import BANNED_USERS, lyrical
from strings import command
from VenomX import app, LOGGER, Platform
from VenomX.misc import db
from VenomX.platforms.telegram_posts import (
    TelegramPostError,
    is_telegram_post_input,
    prepare_public_post,
)
from VenomX.utils.database.assistantdatabase import get_assistant
from VenomX.utils import seconds_to_min, time_to_seconds
from VenomX.utils.database import is_video_allowed
from VenomX.utils.decorators.play import PlayWrapper
from VenomX.utils.formatters import formats
from VenomX.utils.inline.play import (
    play_card_html,
    slider_markup_rich,
    track_markup_rich,
)
from VenomX.utils.inline.playlist import botplaylist_markup
from VenomX.utils.logger import play_logs
from VenomX.utils.rich_msg import rich_user_link, send_rich
from VenomX.utils.stream.stream import stream
from VenomX.utils.notify import notify_owner

_PLAY_LOG = "Play"


async def _play_public_telegram(_, mystic, message, chat_id, video, url, forceplay, user_name):
    if video and not await is_video_allowed(message.chat.id):
        return await mystic.edit_text(_["play_3"])
    details = None
    try:
        assistant = await get_assistant(chat_id)
        details = await prepare_public_post(
            assistant, url, video=bool(video), duration_limit=config.DURATION_LIMIT,
            size_limit=config.TG_VIDEO_FILESIZE_LIMIT if video else config.TG_AUDIO_FILESIZE_LIMIT,
        )
        await stream(
            _, mystic, message.from_user.id, details, chat_id, user_name, message.chat.id,
            video=video, streamtype="telegram", forceplay=forceplay,
        )
    except TelegramPostError as exc:
        LOGGER(_PLAY_LOG).warning("[PLAY] Public Telegram post rejected (%s)", type(exc.__cause__ or exc).__name__)
        return await mystic.edit_text(str(exc))
    except Exception as exc:
        error_type = type(exc).__name__
        LOGGER(_PLAY_LOG).warning("[PLAY] Public Telegram playback failed (%s)", error_type)
        return await mystic.edit_text(str(exc) if error_type == "AssistantErr" else _["general_3"].format(error_type))
    finally:
        if details and not any(item.get("file") == details["path"] for item in db.get(chat_id, ())):
            # The stream may have already queued the file before a card edit failed.
            # Leave queued files to the existing autoclean; only remove orphaned files.
            try:
                Path(details["path"]).unlink(missing_ok=True)
            except OSError as exc:
                LOGGER(_PLAY_LOG).warning("[PLAY] Telegram temp cleanup failed (%s)", type(exc).__name__)
    return await mystic.delete()


@app.on_message(
    command(
        "PLAY_COMMAND",
        prefixes=["/", "!", "%", ",", "@", "#"],
    )
    & filters.group
    & ~BANNED_USERS
)
@PlayWrapper
async def play_commnd(
    client,
    message: Message,
    _,
    chat_id,
    video,
    channel,
    playmode,
    url,
    fplay,
):
    t0 = _time.monotonic()
    telegram_post = is_telegram_post_input(url)
    query_text = "[Telegram post]" if telegram_post else message.text or ""
    LOGGER(_PLAY_LOG).info(
        "[PLAY] command received from user=%s chat=%s text=%s",
        message.from_user.id if message.from_user else "?",
        message.chat.id,
        query_text[:120],
    )
    try:
        from VenomX.utils.rich_msg import status_card

        mystic = await status_card(
            message.chat.id,
            _["play_2"].format(channel) if channel else _["play_1"],
            fallback_message=message,
        )
    except ChatWriteForbidden:
        LOGGER(_PLAY_LOG).warning("[PLAY] ChatWriteForbidden for chat=%s", message.chat.id)
        return
    plist_id = None
    slider = None
    plist_type = None
    spotify = None
    user_id = message.from_user.id
    user_name = rich_user_link(message.from_user)
    audio_telegram = (
        (message.reply_to_message.audio or message.reply_to_message.voice)
        if message.reply_to_message
        else None
    )
    video_telegram = (
        (message.reply_to_message.video or message.reply_to_message.document)
        if message.reply_to_message
        else None
    )
    if telegram_post:
        return await _play_public_telegram(_, mystic, message, chat_id, video, url, fplay, user_name)
    if audio_telegram:
        if audio_telegram.file_size > config.TG_AUDIO_FILESIZE_LIMIT:
            return await mystic.edit_text(_["play_5"])
        duration_min = seconds_to_min(audio_telegram.duration)
        if (audio_telegram.duration) > config.DURATION_LIMIT:
            return await mystic.edit_text(
                _["play_6"].format(config.DURATION_LIMIT_MIN, duration_min)
            )
        file_path = await Platform.telegram.get_filepath(audio=audio_telegram)
        if await Platform.telegram.download(_, message, mystic, file_path):
            message_link = await Platform.telegram.get_link(message)
            file_name = await Platform.telegram.get_filename(audio_telegram, audio=True)
            dur = await Platform.telegram.get_duration(audio_telegram)
            details = {
                "title": file_name,
                "link": message_link,
                "path": file_path,
                "dur": dur,
            }

            try:
                await stream(
                    _,
                    mystic,
                    user_id,
                    details,
                    chat_id,
                    user_name,
                    message.chat.id,
                    streamtype="telegram",
                    forceplay=fplay,
                )
            except Exception as e:
                ex_type = type(e).__name__
                if ex_type == "AssistantErr":
                    err = e
                else:
                    err = _["general_3"].format(ex_type)
                    LOGGER(__name__).error("An error occurred", exc_info=True)
                return await mystic.edit_text(err)
            return await mystic.delete()
        return
    elif video_telegram:
        if not await is_video_allowed(message.chat.id):
            return await mystic.edit_text(_["play_3"])
        if message.reply_to_message.document:
            try:
                ext = video_telegram.file_name.split(".")[-1]
                if ext.lower() not in formats:
                    return await mystic.edit_text(
                        _["play_8"].format(f"{' | '.join(formats)}")
                    )
            except Exception:
                return await mystic.edit_text(
                    _["play_8"].format(f"{' | '.join(formats)}")
                )
        if video_telegram.file_size > config.TG_VIDEO_FILESIZE_LIMIT:
            return await mystic.edit_text(_["play_9"])
        file_path = await Platform.telegram.get_filepath(video=video_telegram)
        if await Platform.telegram.download(_, message, mystic, file_path):
            message_link = await Platform.telegram.get_link(message)
            file_name = await Platform.telegram.get_filename(video_telegram)
            dur = await Platform.telegram.get_duration(video_telegram)
            details = {
                "title": file_name,
                "link": message_link,
                "path": file_path,
                "dur": dur,
            }
            try:
                await stream(
                    _,
                    mystic,
                    user_id,
                    details,
                    chat_id,
                    user_name,
                    message.chat.id,
                    video=True,
                    streamtype="telegram",
                    forceplay=fplay,
                )
            except Exception as e:
                ex_type = type(e).__name__
                if ex_type == "AssistantErr":
                    err = e
                else:
                    LOGGER(__name__).error("An error occurred", exc_info=True)
                    err = _["general_3"].format(ex_type)
                return await mystic.edit_text(err)
            return await mystic.delete()
        return
    elif url:
        if await Platform.youtube.exists(url):
            if "playlist" in url:
                try:
                    details = await Platform.youtube.playlist(
                        url,
                        config.PLAYLIST_FETCH_LIMIT,
                    )
                except Exception as e:
                    LOGGER(_PLAY_LOG).warning(
                        "[PLAY] youtube playlist failed: %s: %s", type(e).__name__, e
                    )
                    return await mystic.edit_text(_["play_3"])
                streamtype = "playlist"
                plist_type = "yt"
                match = re.search(r"[?&]list=([\w-]+)", url)
                if match:
                    plist_id = match.group(1)
                else:
                    plist_id = url.split("/")[-1].split("?")[0]
                img = config.PLAYLIST_IMG_URL
                cap = _["play_10"]
            elif "https://youtu.be" in url:
                videoid = url.split("/")[-1].split("?")[0]
                details, track_id = await Platform.youtube.track(
                    f"https://www.youtube.com/watch?v={videoid}"
                )
                streamtype = "youtube"
                img = details["thumb"]
                cap = _["play_11"].format(
                    details["title"],
                    details["duration_min"],
                )
            else:
                try:
                    details, track_id = await Platform.youtube.track(url)
                except Exception as e:
                    LOGGER(_PLAY_LOG).warning(
                        "[PLAY] youtube playlist failed: %s: %s", type(e).__name__, e
                    )
                    return await mystic.edit_text(_["play_3"])
                streamtype = "youtube"
                img = details["thumb"]
                cap = _["play_11"].format(
                    details["title"],
                    details["duration_min"],
                )
        elif await Platform.spotify.valid(url):
            spotify = True
            if "/radio" in url:
                try:
                    details, plist_id = await Platform.spotify.radio(url)
                except Exception as e:
                    LOGGER(_PLAY_LOG).warning(f"[PLAY] spotify radio failed: {type(e).__name__}: {e}")
                    return await mystic.edit_text(_["play_3"])
                streamtype = "playlist"
                plist_type = "spradio"
                img = config.SPOTIFY_ARTIST_IMG_URL
                cap = _["play_12"].format(message.from_user.first_name)
            elif "track" in url:
                try:
                    details, track_id = await Platform.spotify.track(url)
                except Exception as e:
                    LOGGER(_PLAY_LOG).warning(f"[PLAY] spotify track failed: {type(e).__name__}: {e}")
                    return await mystic.edit_text(_["play_3"])
                streamtype = "youtube"
                img = details["thumb"]
                cap = _["play_11"].format(details["title"], details["duration_min"])
            elif "playlist" in url:
                try:
                    details, plist_id = await asyncio.wait_for(
                        Platform.spotify.playlist(url), timeout=45
                    )
                except Exception as e:
                    LOGGER(_PLAY_LOG).warning(f"[PLAY] spotify playlist failed: {type(e).__name__}: {e}")
                    return await mystic.edit_text(_["play_3"])
                streamtype = "playlist"
                plist_type = "spplay"
                img = config.SPOTIFY_PLAYLIST_IMG_URL
                cap = _["play_12"].format(message.from_user.first_name)
            elif "album" in url:
                try:
                    details, plist_id = await Platform.spotify.album(url)
                except Exception as e:
                    LOGGER(_PLAY_LOG).warning(f"[PLAY] spotify album failed: {type(e).__name__}: {e}")
                    return await mystic.edit_text(_["play_3"])
                streamtype = "playlist"
                plist_type = "spalbum"
                img = config.SPOTIFY_ALBUM_IMG_URL
                cap = _["play_12"].format(message.from_user.first_name)
            elif "artist" in url:
                try:
                    details, plist_id = await Platform.spotify.artist(url)
                except Exception as e:
                    LOGGER(_PLAY_LOG).warning(f"[PLAY] spotify artist failed: {type(e).__name__}: {e}")
                    return await mystic.edit_text(_["play_3"])
                streamtype = "playlist"
                plist_type = "spartist"
                img = config.SPOTIFY_ARTIST_IMG_URL
                cap = _["play_12"].format(message.from_user.first_name)
            else:
                return await mystic.edit_text(_["play_17"])
        elif await Platform.apple.valid(url):
            if "album" in url:
                try:
                    details, track_id = await Platform.apple.track(url)
                except Exception:
                    return await mystic.edit_text(_["play_3"])
                streamtype = "youtube"
                img = details["thumb"]
                cap = _["play_11"].format(details["title"], details["duration_min"])
            elif "playlist" in url:
                spotify = True
                try:
                    details, plist_id = await Platform.apple.playlist(url)
                except Exception:
                    return await mystic.edit_text(_["play_3"])
                streamtype = "playlist"
                plist_type = "apple"
                cap = _["play_13"].format(message.from_user.first_name)
                img = url
            else:
                return await mystic.edit_text(_["play_16"])
        elif await Platform.resso.valid(url):
            try:
                details, track_id = await Platform.resso.track(url)
            except Exception:
                return await mystic.edit_text(_["play_3"])
            streamtype = "youtube"
            img = details["thumb"]
            cap = _["play_11"].format(details["title"], details["duration_min"])
        elif await Platform.saavn.valid(url):
            if "shows" in url:
                return await mystic.edit_text(_["saavn_1"])

            elif await Platform.saavn.is_song(url):
                try:
                    file_path, details = await Platform.saavn.download(url)
                except Exception as e:
                    ex_type = type(e).__name__
                    LOGGER(__name__).error("An error occurred", exc_info=True)
                    return await mystic.edit_text(_["play_3"])
                duration_sec = details["duration_sec"]
                streamtype = "saavn_track"

                if duration_sec > config.DURATION_LIMIT:
                    return await mystic.edit_text(
                        _["play_6"].format(
                            config.DURATION_LIMIT_MIN,
                            details["duration_min"],
                        )
                    )
            elif await Platform.saavn.is_playlist(url):
                try:
                    details = await Platform.saavn.playlist(
                        url, limit=config.PLAYLIST_FETCH_LIMIT
                    )
                    streamtype = "saavn_playlist"
                except Exception as e:
                    ex_type = type(e).__name__
                    LOGGER(__name__).error("An error occurred", exc_info=True)
                    return await mystic.edit_text(_["play_3"])

                if len(details) == 0:
                    return await mystic.edit_text(_["play_3"])
            try:
                await stream(
                    _,
                    mystic,
                    user_id,
                    details,
                    chat_id,
                    user_name,
                    message.chat.id,
                    streamtype=streamtype,
                    forceplay=fplay,
                )
            except Exception as e:
                ex_type = type(e).__name__
                if ex_type == "AssistantErr":
                    err = e
                else:
                    err = _["general_3"].format(ex_type)
                    LOGGER(__name__).error("An error occurred", exc_info=True)
                return await mystic.edit_text(err)
            return await mystic.delete()

        elif await Platform.soundcloud.valid(url):
            try:
                details, track_path = await Platform.soundcloud.download(url)
            except Exception:
                return await mystic.edit_text(_["play_3"])
            duration_sec = details["duration_sec"]
            if duration_sec > config.DURATION_LIMIT:
                return await mystic.edit_text(
                    _["play_6"].format(
                        config.DURATION_LIMIT_MIN,
                        details["duration_min"],
                    )
                )
            try:
                await stream(
                    _,
                    mystic,
                    user_id,
                    details,
                    chat_id,
                    user_name,
                    message.chat.id,
                    streamtype="soundcloud",
                    forceplay=fplay,
                )
            except Exception as e:
                ex_type = type(e).__name__
                if ex_type == "AssistantErr":
                    err = e
                else:
                    LOGGER(__name__).error("An error occurred", exc_info=True)
                    err = _["general_3"].format(ex_type)
                return await mystic.edit_text(err)
            return await mystic.delete()
        else:
            if not await Platform.telegram.is_streamable_url(url):
                return await mystic.edit_text(_["play_19"])

            await mystic.edit_text(_["str_2"])
            try:
                await stream(
                    _,
                    mystic,
                    message.from_user.id,
                    url,
                    chat_id,
                    message.from_user.first_name,
                    message.chat.id,
                    video=video,
                    streamtype="index",
                    forceplay=fplay,
                )
            except Exception as e:
                ex_type = type(e).__name__
                if ex_type == "AssistantErr":
                    err = e
                else:
                    LOGGER(__name__).error("An error occurred", exc_info=True)
                    err = _["general_3"].format(ex_type)
                return await mystic.edit_text(err)
            return await play_logs(message, streamtype="M3u8 or Index Link")
    else:
        if len(message.command) < 2:
            from VenomX.utils.rich_msg import edit_rich, rich_esc

            return await edit_rich(
                message.chat.id,
                mystic.id,
                f"<p>{rich_esc(_['playlist_1'])}</p>{botplaylist_markup(_)}",
            )
        slider = True
        query = " ".join(message.command[1:])
        if "-v" in query:
            query = query.replace("-v", "")
        LOGGER(_PLAY_LOG).info(
            "[PLAY] YouTube search query='%s' (track call starting)", query[:80]
        )
        track_t0 = _time.monotonic()
        try:
            details, track_id = await Platform.youtube.track(query)
            LOGGER(_PLAY_LOG).info(
                "[PLAY] track() returned in %.1fs title=%s vidid=%s",
                _time.monotonic() - track_t0,
                details.get("title", "?")[:40],
                track_id,
            )
        except Exception as e:
            LOGGER(_PLAY_LOG).error(
                "[PLAY] track() FAILED after %.1fs err=%s",
                _time.monotonic() - track_t0,
                e,
            )
            try:
                await notify_owner(
                    "Play.track",
                    e,
                    f"query={query[:80]} user={user_id} chat={message.chat.id}",
                )
            except Exception:
                pass
            return await mystic.edit_text(_["play_3"])
        streamtype = "youtube"
    if str(playmode) == "Direct":
        if plist_type:
            pass
        elif details["duration_min"]:
            duration_sec = time_to_seconds(details["duration_min"])
            if duration_sec > config.DURATION_LIMIT:
                return await mystic.edit_text(
                    _["play_6"].format(
                        config.DURATION_LIMIT_MIN,
                        details["duration_min"],
                    )
                )
        else:
            # A track whose length is unknown — a live stream, a broadcast —
            # used to stop and ask whether to play it, with buttons to choose
            # audio or video. The answer was always the same in a voice chat,
            # and the prompt was one more thing between the command and the
            # music, so it plays straight away now.
            LOGGER(_PLAY_LOG).info(
                "[PLAY] unknown duration for %s, playing directly",
                details.get("vidid", "?"),
            )
        try:
            LOGGER(_PLAY_LOG).info(
                "[PLAY] stream() call starting (Direct mode) %s",
                ("vidid=" + str(details.get("vidid"))) if isinstance(details, dict)
                else f"playlist={plist_type} entries={len(details)}",
            )
            stream_t0 = _time.monotonic()
            await stream(
                _,
                mystic,
                user_id,
                details,
                chat_id,
                user_name,
                message.chat.id,
                video=video,
                streamtype=streamtype,
                spotify=spotify,
                forceplay=fplay,
            )
            LOGGER(_PLAY_LOG).info(
                "[PLAY] stream() completed in %.1fs",
                _time.monotonic() - stream_t0,
            )
        except Exception as e:
            ex_type = type(e).__name__
            LOGGER(_PLAY_LOG).error(
                "[PLAY] stream() FAILED in %.1fs err=%s (%s)",
                _time.monotonic() - stream_t0,
                e,
                ex_type,
            )
            try:
                await notify_owner(
                    "Play.stream",
                    e,
                    f"vidid={details.get('vidid', '?') if isinstance(details, dict) else '?'} user={user_id} chat={message.chat.id} type={ex_type}",
                )
            except Exception:
                pass
            if ex_type == "AssistantErr":
                err = str(e)
            else:
                LOGGER(__name__).error("An error occurred", exc_info=True)

                err = _["general_3"].format(ex_type)
            return await mystic.edit_text(err)
        await mystic.delete()
        return await play_logs(
            message,
            streamtype=streamtype,
            thumbnail=details.get("thumb") if isinstance(details, dict) else None,
        )
    else:
        if plist_type:
            ran_hash = "".join(
                random.choices(string.ascii_uppercase + string.digits, k=10)
            )
            lyrical[ran_hash] = plist_id
            await mystic.delete()
            # No playlist confirmation message. It named the source and the
            # person who asked, said nothing the queue does not already show,
            # and sat in the chat as a screen between the command and the
            # music — which reads as the bot waiting for something.
            LOGGER(_PLAY_LOG).info(
                "[PLAY] playlist queued: type=%s entries=%s",
                plist_type, len(details) if hasattr(details, "__len__") else "?",
            )
            return await play_logs(
                message,
                streamtype=f"Playlist : {plist_type}",
                thumbnail=img,
            )
        else:
            if slider:
                slider_rows = slider_markup_rich(
                    _,
                    track_id,
                    message.from_user.id,
                    query,
                    0,
                    "c" if channel else "g",
                    "f" if fplay else "d",
                )
                if not await send_rich(
                    message.chat.id,
                    play_card_html(
                        _,
                        _["play_11"].format(
                            details["title"].title(),
                            details["duration_min"],
                        ),
                        slider_rows,
                    ),
                ):
                    return await mystic.edit_text(_["general_6"])
                await mystic.delete()
                return await play_logs(
                    message,
                    streamtype=f"Searched on Youtube",
                    thumbnail=details.get("thumb"),
                )
            else:
                track_rows = track_markup_rich(
                    _,
                    track_id,
                    message.from_user.id,
                    "c" if channel else "g",
                    "f" if fplay else "d",
                )
                if not await send_rich(
                    message.chat.id,
                    play_card_html(_, cap, track_rows),
                ):
                    return await mystic.edit_text(_["general_6"])
                await mystic.delete()
                return await play_logs(
                    message,
                    streamtype=f"URL Searched Inline",
                    thumbnail=img,
                )
