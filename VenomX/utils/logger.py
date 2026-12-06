import logging
from html import escape

from pyrogram.enums import ParseMode

from config import LOG, LOGGER_ID
from VenomX import app
from VenomX.utils.database import is_on_off
from VenomX.utils.rich_msg import pemoji, rich_heading, rich_img, rich_note, send_rich


def _identity(entity):
    if entity is None:
        return "—"
    name = escape(getattr(entity, "title", None) or getattr(entity, "first_name", None) or "—")
    username = getattr(entity, "username", None)
    if username:
        handle = escape(username)
        name = f'<a href="https://t.me/{handle}">{name}</a> · @{handle}'
    return f"{name}<br><code>{entity.id}</code>"


async def play_logs(message, streamtype, thumbnail=None):
    if message.chat.id == LOGGER_ID or not await is_on_off(LOG):
        return
    sender = message.from_user or getattr(message, "sender_chat", None)
    parts = (message.text or "").split(None, 1)
    query = (parts[-1] if parts else "—")[:120]
    body = rich_img(thumbnail)
    body += rich_heading(f"{pemoji('🎵')} {escape(app.name or 'VenomMusic')} · Play log")
    body += rich_note(f"{pemoji('🔎')} <b>Query</b><br>{escape(query)}")
    body += rich_note(f"{pemoji('📡')} <b>Stream</b><br>{escape(str(streamtype))}")
    body += rich_note(f"{pemoji('👥')} <b>Chat</b><br>{_identity(message.chat)}")
    body += rich_note(f"{pemoji('👤')} <b>Requested by</b><br>{_identity(sender)}")
    if not await send_rich(LOGGER_ID, body):
        try:
            await app.send_message(
                LOGGER_ID,
                f"Play log\nQuery: {query}\nStream: {streamtype}\nChat: {message.chat.id}\n"
                f"Requested by: {getattr(sender, 'id', '—')}",
                parse_mode=ParseMode.DISABLED,
            )
        except Exception:
            logging.getLogger(__name__).warning("Could not send playback log", exc_info=True)
