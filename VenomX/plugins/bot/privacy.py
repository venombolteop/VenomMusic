from pyrogram import filters
from pyrogram.types import Message

import config
from VenomX import app
from VenomX.utils.rich_msg import (
    pemoji,
    rich_esc,
    rich_heading,
    rich_url_button,
    rich_button_row,
    send_rich,
)

def privacy_html():
    name = rich_esc(app.name or "VenomMusic")
    if app.username:
        name = f'<a href="https://t.me/{app.username}">{name}</a>'
    return (
        rich_heading(f'{pemoji("🔒")} ᴘʀɪᴠᴀᴄʏ ᴢᴏɴᴇ', level=4)
        + "<table bordered striped compact>"
        + f"<tr><td>{pemoji('🔒')} ʙᴏᴛ</td><td><b>{name}</b></td></tr>"
        + f"<tr><td>{pemoji('🔗')} ᴘᴏʟɪᴄʏ</td>"
        + f"<td><a href='{config.PRIVACY_LINK}'>ᴘʀɪᴠᴀᴄʏ ᴇxᴇᴄᴜᴛᴏʀ</a></td></tr>"
        + f"<tr><td>{pemoji('💬')} ꜱᴜᴘᴘᴏʀᴛ</td>"
        + f"<td><a href='{config.SUPPORT_GROUP}'>ꜱᴜᴘᴘᴏʀᴛ ᴛᴇᴀᴍ</a></td></tr>"
        + "</table>"
    )


@app.on_message(filters.command("privacy"))
async def privacy(client, message: Message):
    await send_rich(
        message.chat.id,
        privacy_html()
        + rich_button_row(
            rich_url_button("🔒 ᴠɪᴇᴡ ᴘᴏʟɪᴄʏ", config.PRIVACY_LINK),
        ),
    )
