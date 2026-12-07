from VenomX import app
from VenomX.utils.rich_msg import (
    no_preview,
    pemoji,
    reply_note,
    rich_esc,
    rich_heading,
    rich_note,
    send_rich,
    status_card,
)
from pyrogram import filters
from pyrogram.enums import ParseMode


@app.on_message(filters.command("me"))
async def ids(_, message):
    reply = message.reply_to_message
    rows = (
        f"<tr><td>{pemoji('👤')} <b>ʏᴏᴜʀ ɪᴅ</b></td>"
        f"<td><code>{message.from_user.id}</code></td></tr>"
    )
    if reply:
        rows += (
            f"<tr><td>{pemoji('👥')} <b>ʀᴇᴘʟɪᴇᴅ ᴜꜱᴇʀ</b></td>"
            f"<td><code>{reply.from_user.id}</code></td></tr>"
        )
    rows += (
        f"<tr><td>{pemoji('💬')} <b>ᴄʜᴀᴛ ɪᴅ</b></td>"
        f"<td><code>{message.chat.id}</code></td></tr>"
    )
    body = rich_heading(f"{pemoji('🆔')} ᴜꜱᴇʀ & ᴄʜᴀᴛ ɪᴅꜱ", level=4)
    body += f"<table bordered striped compact>{rows}</table>"
    body += rich_note(f"{pemoji('✨')} Share these IDs only with trusted admins.")
    await send_rich(message.chat.id, body)

####

@app.on_message(filters.command('id'))
async def getid(client, message):
    chat = message.chat
    your_id = message.from_user.id
    message_id = message.id
    reply = message.reply_to_message

    text = f"**[ᴍᴇssᴀɢᴇ ɪᴅ:]({message.link})** `{message_id}`\n"
    text += f"**[ʏᴏᴜʀ ɪᴅ:](tg://user?id={your_id})** `{your_id}`\n"

    if not message.command:
        message.command = message.text.split()

    if not message.command:
        message.command = message.text.split()

    if len(message.command) == 2:
        try:
            split = message.text.split(None, 1)[1].strip()
            user_id = (await client.get_users(split)).id
            text += f"**[ᴜsᴇʀ ɪᴅ:](tg://user?id={user_id})** `{user_id}`\n"

        except Exception:
            return await reply_note(message, "❌ ᴛʜɪs ᴜsᴇʀ ᴅᴏᴇsɴ'ᴛ ᴇxɪsᴛ.", quote=True)

    text += f"**[ᴄʜᴀᴛ ɪᴅ:](https://t.me/{chat.username})** `{chat.id}`\n\n"

    if (
        not getattr(reply, "empty", True)
        and not message.forward_from_chat
        and not reply.sender_chat
    ):
        text += f"**[ʀᴇᴘʟɪᴇᴅ ᴍᴇssᴀɢᴇ ɪᴅ:]({reply.link})** `{reply.id}`\n"
        text += f"**[ʀᴇᴘʟɪᴇᴅ ᴜsᴇʀ ɪᴅ:](tg://user?id={reply.from_user.id})** `{reply.from_user.id}`\n\n"

    if reply and reply.forward_from_chat:
        text += f"ᴛʜᴇ ғᴏʀᴡᴀʀᴅᴇᴅ ᴄʜᴀɴɴᴇʟ, {reply.forward_from_chat.title}, ʜᴀs ᴀɴ ɪᴅ ᴏғ `{reply.forward_from_chat.id}`\n\n"
        print(reply.forward_from_chat)

    if reply and reply.sender_chat:
        text += f"ɪᴅ ᴏғ ᴛʜᴇ ʀᴇᴘʟɪᴇᴅ ᴄʜᴀᴛ/ᴄʜᴀɴɴᴇʟ, ɪs `{reply.sender_chat.id}`"
        print(reply.sender_chat)

    await reply_note(message, 
        text,
        link_preview_options=no_preview(),
        parse_mode=ParseMode.DEFAULT,
  )
