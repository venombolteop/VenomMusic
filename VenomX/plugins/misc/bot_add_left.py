
# All rights reserved.
#
# Bot added/left logger — rich-message cards (Bot API 10.3).
#

from pyrogram import filters
from pyrogram.types import Message

from config import LOG, LOGGER_ID
from VenomX import app
from VenomX.utils.database import delete_served_chat, get_assistant, is_on_off
from VenomX.utils.rich_msg import (
    pemoji,
    rich_esc,
    rich_heading,
    rich_note,
    rich_url_button,
    rich_button_row,
    send_rich,
)


@app.on_message(filters.new_chat_members)
async def on_bot_added(_, message):
    try:
        if not await is_on_off(LOG):
            return

        userbot = await get_assistant(message.chat.id)
        chat = message.chat
        for members in message.new_chat_members:
            if members.id == app.id:
                count = await app.get_chat_members_count(chat.id)
                username = (
                    message.chat.username if message.chat.username else "ᴘʀɪᴠᴀᴛᴇ ᴄʜᴀᴛ"
                )
                adder = message.from_user
                adder_name = rich_esc((adder.first_name if adder else "Unknown") or "Unknown")
                adder_id = adder.id if adder else 0
                body = rich_heading(
                    f"{pemoji('🧮')} #New_Group", level=4
                )
                body += (
                    "<table bordered striped compact>"
                    f"<tr><td>{pemoji('🚀')} <b>ᴄʜᴀᴛ ɴᴀᴍᴇ</b></td>"
                    f"<td><b>{rich_esc(message.chat.title)}</b></td></tr>"
                    f"<tr><td>{pemoji('🔗')} <b>ᴄʜᴀᴛ ɪᴅ</b></td>"
                    f"<td><code>{message.chat.id}</code></td></tr>"
                    f"<tr><td>{pemoji('👥')} <b>ᴜꜱᴇʀɴᴀᴍᴇ</b></td>"
                    f"<td>@{rich_esc(username)}</td></tr>"
                    f"<tr><td>{pemoji('🎧')} <b>ᴍᴇᴍʙᴇʀꜱ</b></td>"
                    f"<td>{count}</td></tr>"
                    f"<tr><td>{pemoji('✨')} <b>ᴀᴅᴅᴇᴅ ʙʏ</b></td>"
                    f"<td>{adder_name}</td></tr>"
                    "</table>"
                )
                body += rich_note(
                    f"{pemoji('✨')} Bot joined this chat successfully."
                )
                await send_rich(
                    LOGGER_ID,
                    body
                    + rich_button_row(
                        rich_url_button(
                            f"{pemoji('✨')} ᴀᴅᴅᴇᴅ ʙʏ: {adder_name}",
                            f"tg://user?id={adder_id}",
                        )
                    ),
                )
                if message.chat.username:
                    await userbot.join_chat(message.chat.username)
    except Exception:
        pass


@app.on_message(filters.left_chat_member)
async def on_bot_kicked(_, message: Message):
    try:
        if not await is_on_off(LOG):
            return
        userbot = await get_assistant(message.chat.id)

        left_chat_member = message.left_chat_member
        if left_chat_member and left_chat_member.id == app.id:
            remover = message.from_user
            remove_by = rich_esc(
                remover.first_name if remover else "𝐔ɴᴋɴᴏᴡɴ 𝐔ꜱᴇʀ"
            )
            title = rich_esc(message.chat.title or "unknown")
            username = (
                f"@{rich_esc(message.chat.username)}" if message.chat.username else "ᴘʀɪᴠᴀᴛᴇ ᴄʜᴀᴛ"
            )
            chat_id = message.chat.id
            remover_id = remover.id if remover else 0
            left = rich_heading(
                f"{pemoji('⚠')} #Left_group", level=4
            )
            left += (
                "<table bordered striped compact>"
                f"<tr><td>{pemoji('🚀')} <b>ᴄʜᴀᴛ ɴᴀᴍᴇ</b></td>"
                f"<td><b>{title}</b></td></tr>"
                f"<tr><td>{pemoji('🔗')} <b>ᴄʜᴀᴛ ɪᴅ</b></td>"
                f"<td><code>{chat_id}</code></td></tr>"
                f"<tr><td>{pemoji('👥')} <b>ᴜꜱᴇʀɴᴀᴍᴇ</b></td>"
                f"<td>{username}</td></tr>"
                f"<tr><td>{pemoji('✨')} <b>ʀᴇᴍᴏᴠᴇᴅ ʙʏ</b></td>"
                f"<td>{remove_by}</td></tr>"
                "</table>"
            )
            left += rich_note(
                f"{pemoji('⚠')} Bot was removed from this chat."
            )
            await send_rich(
                LOGGER_ID,
                left
                + rich_button_row(
                    rich_url_button(
                        f"{pemoji('✨')} ʀᴇᴍᴏᴠᴇᴅ ʙʏ: {remove_by}",
                        f"tg://user?id={remover_id}",
                    )
                ),
            )
            await delete_served_chat(chat_id)
            await userbot.leave_chat(chat_id)
    except Exception as e:
        pass
