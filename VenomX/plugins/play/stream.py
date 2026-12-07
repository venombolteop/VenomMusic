
# All rights reserved.
#

from pyrogram import filters
from pyrogram.errors import ChatWriteForbidden
from pyrogram.types import Message
from pytgcalls.exceptions import NoActiveGroupCall

import config
from config import BANNED_USERS
from strings import command
from VenomX import app
from VenomX.core.call import Ayush
from VenomX.utils.decorators.play import PlayWrapper
from VenomX.utils.logger import play_logs
from VenomX.utils.stream.stream import stream
from VenomX.utils.rich_msg import (
    pemoji,
    reply_note,
    rich_esc,
    rich_heading,
    rich_note,
    send_rich,
    status_card,
)


@app.on_message(command("STREAM_COMMAND") & filters.group & ~BANNED_USERS)
@PlayWrapper
async def stream_command(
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
    if url:
        try:
            mystic = await status_card(message.chat.id, 
                _["play_2"].format(channel) if channel else _["play_1"]
            )
        except ChatWriteForbidden:
            return
        try:
            await Ayush.stream_call(url)
        except NoActiveGroupCall:
            await mystic.edit_text(
                "There's an issue with the bot. please report it to my Owner and ask them to check logger group"
            )
            _title = rich_esc(message.chat.title or "ᴜɴᴋɴᴏᴡɴ ᴄʜᴀᴛ")
            _uname = f"@{message.chat.username}" if message.chat.username else "ɴᴏɴᴇ"
            body = rich_heading(
                f"{pemoji('🔇')} #No_Voice_Chat", level=4
            )
            body += (
                "<table bordered striped compact>"
                f"<tr><td>{pemoji('🚀')} <b>ᴄʜᴀᴛ</b></td>"
                f"<td>{_title}</td></tr>"
                f"<tr><td>{pemoji('🆔')} <b>ᴄʜᴀᴛ ɪᴅ</b></td>"
                f"<td><code>{message.chat.id}</code></td></tr>"
                f"<tr><td>{pemoji('🔗')} <b>ᴜꜱᴇʀɴᴀᴍᴇ</b></td>"
                f"<td>{_uname}</td></tr>"
                "</table>"
            )
            body += rich_note(
                f"{pemoji('✨')} Start a voice chat and try again."
            )
            return await send_rich(config.LOGGER_ID, body)
        except Exception as e:
            return await mystic.edit_text(_["general_3"].format(type(e).__name__))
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
                video=True,
                streamtype="index",
            )
        except Exception as e:
            ex_type = type(e).__name__
            err = e if ex_type == "AssistantErr" else _["general_3"].format(ex_type)
            return await mystic.edit_text(err)
        return await play_logs(message, streamtype="M3u8 or Index Link")
    else:
        await reply_note(message, _["str_1"])
