
# All rights reserved.
#

from pyrogram.types import Message

from config import PRIVATE_BOT_MODE, PLAYLIST_IMG_URL
from config import adminlist
from strings import get_string
from VenomX import Platform, app
from VenomX.misc import SUDOERS
from VenomX.utils.database import (
    get_cmode,
    get_lang,
    get_playmode,
    get_playtype,
    is_active_chat,
    is_commanddelete_on,
    is_maintenance,
    is_served_private_chat,
)
from VenomX.utils.inline import botplaylist_markup
from VenomX.utils.rich_msg import (
    pemoji,
    rich_button,
    rich_button_row,
    rich_esc,
    rich_heading,
    rich_img,
    rich_note,
    reply_note,
    send_rich,
)

links = {}


def PlayWrapper(command):
    async def wrapper(client, message):
        language = await get_lang(message.chat.id)
        _ = get_string(language)
        if message.sender_chat:
            return await send_rich(
                message.chat.id,
                rich_heading(f'{pemoji("⚠")} ᴀᴄᴄᴇꜱꜱ ɴᴏᴛᴇ', level=4)
                + ("<table bordered striped compact>"
                   f"<tr><td>{pemoji('⚠')} <b>ᴡʜʏ</b></td>"
                   f"<td>{rich_esc(_['general_4'])}</td></tr>"
                   "</table>")
                + rich_button_row(
                    rich_button("❓ ᴋᴀɪꜱᴇ ꜰɪx ᴋᴀʀᴇ ꜱɪʀ", callback_data="AnonymousAdmin", style="danger"),
                ),
            )

        if await is_maintenance() is False:
            if message.from_user.id not in SUDOERS:
                return

        if PRIVATE_BOT_MODE == str(True):
            if not await is_served_private_chat(message.chat.id):
                await reply_note(message, 
                    "**PRIVATE MUSIC BOT**\n\nOnly For Authorized chats from the owner ask my owner to allow your chat first."
                )
                return await app.leave_chat(message.chat.id)
        if await is_commanddelete_on(message.chat.id):
            try:
                await message.delete()
            except Exception:
                pass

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
        url = await Platform.youtube.url(message)
        if audio_telegram is None and video_telegram is None and url is None:
            if len(message.command) < 2:
                if "stream" in message.command:
                    return await reply_note(message, _["str_1"])
                buttons = botplaylist_markup(_)
                return await send_rich(
                    message.chat.id,
                    rich_img(PLAYLIST_IMG_URL)
                    + rich_heading(f'{pemoji("🎵")} ᴠᴇɴᴏᴍ ᴘʟᴀʏʟɪꜱᴛ ᴢᴏɴᴇ', level=4)
                    + rich_note(f"{pemoji('🎵')} {rich_esc(_['playlist_1'])}")
                    + buttons,
                )
        if message.command[0][0] == "c":
            chat_id = await get_cmode(message.chat.id)
            if chat_id is None:
                return await reply_note(message, _["setting_12"])
            try:
                chat = await app.get_chat(chat_id)
            except Exception:
                return await reply_note(message, _["cplay_4"])
            channel = chat.title
        else:
            chat_id = message.chat.id
            channel = None
        try:
            is_call_active = (await app.get_chat(chat_id)).is_call_active
            if not is_call_active:
                return await reply_note(message, 
                    "**No active video chat found **\n\nPlease make sure you started the voicechat."
                )
        except Exception:
            pass

        playmode = await get_playmode(message.chat.id)
        playty = await get_playtype(message.chat.id)
        if playty != "Everyone":
            if message.from_user.id not in SUDOERS:
                admins = adminlist.get(message.chat.id)
                if not admins:
                    return await reply_note(message, _["admin_18"])
                else:
                    if message.from_user.id not in admins:
                        return await reply_note(message, _["play_4"])
        if message.command[0][0] == "v":
            video = True
        else:
            if "-v" in message.text:
                video = True
            else:
                video = True if message.command[0][1] == "v" else None
        if message.command[0][-1] == "e":
            if not await is_active_chat(chat_id):
                return await reply_note(message, _["play_18"])
            fplay = True
        else:
            fplay = None

        return await command(
            client,
            message,
            _,
            chat_id,
            video,
            channel,
            playmode,
            url,
            fplay,
        )

    return wrapper
