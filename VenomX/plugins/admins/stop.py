
# All rights reserved.
#
from pyrogram import filters
from pyrogram.types import Message

from config import BANNED_USERS, adminlist
from strings import get_string, command
from VenomX import app
from VenomX.core.call import Ayush
from VenomX.misc import SUDOERS, db
from VenomX.plugins import extra_plugins_enabled
from VenomX.utils.database import (
    delete_filter,
    get_cmode,
    get_lang,
    is_active_chat,
    is_commanddelete_on,
    is_maintenance,
    is_nonadmin_chat,
    set_loop,
)
from VenomX.utils.rich_cards import send_card, stopped_card
from VenomX.utils.rich_msg import (
    pemoji,
    rich_button,
    rich_button_row,
    rich_esc,
    rich_heading,
    reply_note,
    send_rich,
)


@app.on_message(command("STOP_COMMAND") & filters.group & ~BANNED_USERS)
async def stop_music(cli, message: Message):
    if await is_maintenance() is False:
        if message.from_user.id not in SUDOERS:
            return
    if not len(message.command) < 2:
        if extra_plugins_enabled:
            if not message.command[0][0] == "c" and not message.command[0][0] == "e":
                filter = " ".join(message.command[1:])
                deleted = await delete_filter(message.chat.id, filter)
                if deleted:
                    return await reply_note(message, f"**ᴅᴇʟᴇᴛᴇᴅ ғɪʟᴛᴇʀ {filter}.**")
                else:
                    return await reply_note(message, "**ɴᴏ sᴜᴄʜ ғɪʟᴛᴇʀ.**")

    if await is_commanddelete_on(message.chat.id):
        try:
            await message.delete()
        except Exception:
            pass
    try:
        language = await get_lang(message.chat.id)
        _ = get_string(language)
    except Exception:
        _ = get_string("en")

    if message.sender_chat:
        return await send_rich(
            message.chat.id,
            rich_heading(f'{pemoji("⚠")} ᴀɴᴏɴʏᴍᴏᴜs ᴀᴅᴍɪɴ ᴅᴇᴛᴇᴄᴛᴇᴅ', level=4)
            + ("<table bordered striped compact>"
                   f"<tr><td>{pemoji('⚠')} <b>ᴡʜʏ</b></td>"
                   f"<td>{rich_esc(_['general_4'])}</td></tr>"
                   "</table>")
            + rich_button_row(
                rich_button("❓ ʜᴏᴡ ᴛᴏ ꜰɪx ᴛʜɪꜱ?", callback_data="AnonymousAdmin", style="danger"),
            ),
        )

    if message.command[0][0] == "c":
        chat_id = await get_cmode(message.chat.id)
        if chat_id is None:
            return await reply_note(message, _["setting_12"])
        try:
            await app.get_chat(chat_id)
        except Exception:
            return await reply_note(message, _["cplay_4"])
    else:
        chat_id = message.chat.id
    if not await is_active_chat(chat_id):
        return await reply_note(message, _["general_6"])
    is_non_admin = await is_nonadmin_chat(message.chat.id)
    if not is_non_admin:
        if message.from_user.id not in SUDOERS:
            admins = adminlist.get(message.chat.id)
            if not admins:
                return await reply_note(message, _["admin_18"])
            else:
                if message.from_user.id not in admins:
                    return await reply_note(message, _["admin_19"])
    try:
        check = db.get(chat_id)
        if check[0].get("mystic"):
            await check[0].get("mystic").delete()
    except Exception:
        pass
    try:
        entry = (db.get(chat_id) or [{}])[0]
    except Exception:
        entry = {}
    mention = message.from_user.mention
    await Ayush.stop_stream(chat_id)
    await set_loop(chat_id, 0)
    await send_card(
        message,
        stopped_card(_, chat_id, user=message.from_user, entry=entry),
        _["admin_9"].format(mention),
    )
