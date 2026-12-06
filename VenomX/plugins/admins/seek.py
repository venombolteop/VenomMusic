
# All rights reserved.
#

from pyrogram import filters
from pyrogram.types import Message

from config import BANNED_USERS
from strings import command
from VenomX.utils.exceptions import AssistantErr
from VenomX.utils.playback_download import cached_playback
from VenomX import Platform, app
from VenomX.core.call import Ayush
from VenomX.misc import db
from VenomX.utils.database import get_instant_play
from VenomX.utils import AdminRightsCheck, seconds_to_min
from VenomX.utils.rich_cards import seek_card
from VenomX.utils.rich_msg import edit_rich, reply_note, status_card


@app.on_message(command("SEEK_COMMAND") & filters.group & ~BANNED_USERS)
@AdminRightsCheck
async def seek_comm(cli, message: Message, _, chat_id):
    return await _seek(message, _, chat_id, backward=False)


@app.on_message(command("SEEK_BACK_COMMAND") & filters.group & ~BANNED_USERS)
@AdminRightsCheck
async def seek_back_comm(cli, message: Message, _, chat_id):
    return await _seek(message, _, chat_id, backward=True)


async def _seek(message, _, chat_id, backward):
    if len(message.command) == 1:
        return await reply_note(message, _["admin_28"])
    query = message.command[1].strip()
    if not query.isdecimal():
        return await reply_note(message, _["admin_29"])
    playing = db.get(chat_id)
    if not playing:
        return await reply_note(message, _["queue_2"])
    duration_seconds = int(playing[0]["seconds"])
    if duration_seconds == 0:
        return await reply_note(message, _["admin_30"])
    file_path = playing[0]["file"]
    if "index_" in file_path or "live_" in file_path:
        return await reply_note(message, _["admin_30"])
    duration_played = int(playing[0]["played"])
    duration_to_skip = int(query)
    duration = playing[0]["dur"]
    if backward:
        if (duration_played - duration_to_skip) <= 10:
            return await reply_note(message, 
                _["admin_31"].format(seconds_to_min(duration_played), duration)
            )
        to_seek = duration_played - duration_to_skip + 1
    else:
        if (duration_seconds - (duration_played + duration_to_skip)) <= 10:
            return await reply_note(message, 
                _["admin_31"].format(seconds_to_min(duration_played), duration)
            )
        to_seek = duration_played + duration_to_skip + 1
    mystic = await status_card(message.chat.id, _["admin_32"])
    if "vid_" in file_path:
        streamtype = playing[0]["streamtype"]
        video = True if str(streamtype) == "video" else False
        vidid = playing[0]["vidid"]
        file_path = await cached_playback(vidid, video)
        if not file_path:
            from VenomX.utils.stream.stream import _api_stream_url

            file_path = await _api_stream_url(vidid, video)
            if not file_path:
                try:
                    n, file_path = await Platform.youtube.stream_url(
                        vidid, videoid=True, video=video
                    )
                except AssistantErr as exc:
                    return await mystic.edit_text(str(exc))
                if n == 0:
                    n, file_path = await Platform.youtube.video(vidid, True)
                    if n == 0:
                        return await reply_note(message, _["admin_30"])
    try:
        await Ayush.seek_stream(
            chat_id,
            file_path,
            seconds_to_min(to_seek),
            duration,
            playing[0]["streamtype"],
        )
    except Exception:
        return await mystic.edit_text(_["admin_34"])
    card = seek_card(
        _, chat_id,
        user=message.from_user,
        position=seconds_to_min(to_seek),
        entry=playing[0],
    )
    if not (mystic.id and await edit_rich(message.chat.id, mystic.id, card)):
        await mystic.edit_text(_["admin_33"].format(seconds_to_min(to_seek)))
