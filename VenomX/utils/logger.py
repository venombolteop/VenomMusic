import logging
from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo

from pyrogram.enums import ParseMode

from config import LOG, LOGGER_ID
from VenomX import app
from VenomX.utils.database import is_on_off
from VenomX.utils.rich_msg import pemoji, rich_heading, rich_img, rich_note, send_rich


def _ist_now():
    """Current IST time as (label, unix) for a Telegram time link."""
    try:
        now = datetime.now(ZoneInfo("Asia/Kolkata"))
        label = now.strftime("%I:%M %p IST · %d %b %Y")
        return label, int(now.timestamp())
    except Exception:
        now = datetime.utcnow()
        return now.strftime("%I:%M %p UTC · %d %b %Y"), int(now.timestamp())


def _identity(entity):
    if entity is None:
        return "—"
    name = escape(getattr(entity, "title", None) or getattr(entity, "first_name", None) or "—")
    username = getattr(entity, "username", None)
    if username:
        handle = escape(username)
        name = f'<a href="https://t.me/{handle}">{name}</a><br>@{handle}'
    return f"{name}<br><code>{entity.id}</code>"


async def play_logs(message, streamtype, thumbnail=None):
    if message.chat.id == LOGGER_ID or not await is_on_off(LOG):
        return
    sender = message.from_user or getattr(message, "sender_chat", None)
    parts = (message.text or "").split(None, 1)
    query = (parts[-1] if parts else "—")[:120]
    when_label, when_unix = _ist_now()
    when = (
        f'<a href="tg://time?unix={when_unix}&amp;format=wDT">'
        f"{escape(when_label)}</a>"
    )

    body = rich_img(thumbnail)
    body += rich_heading(f"{pemoji('🎵')} {escape(app.name or 'VenomMusic')} · ᴘʟᴀʏ ʟᴏɢ")
    body += (
        f"<blockquote>{pemoji('🕒')} <i>{when}</i></blockquote>"
    )
    body += (
        "<table bordered striped compact>"
        f"<tr><td>{pemoji('🔎')} <b>Query</b></td><td>{escape(query)}</td></tr>"
        f"<tr><td>{pemoji('📡')} <b>Stream</b></td><td>{escape(str(streamtype))}</td></tr>"
        f"<tr><td>{pemoji('👥')} <b>Chat</b></td><td>{_identity(message.chat)}</td></tr>"
        f"<tr><td>{pemoji('👤')} <b>Requested by</b></td><td>{_identity(sender)}</td></tr>"
        "</table>"
    )
    body += rich_note(f"{pemoji('✨')} <i>Playback request logged successfully.</i>")

    if not await send_rich(LOGGER_ID, body):
        try:
            await app.send_message(
                LOGGER_ID,
                f"Play log\nTime: {when_label}\nQuery: {query}\nStream: {streamtype}\n"
                f"Chat: {message.chat.id}\nRequested by: {getattr(sender, 'id', '—')}",
                parse_mode=ParseMode.DISABLED,
            )
        except Exception:
            logging.getLogger(__name__).warning("Could not send playback log", exc_info=True)
