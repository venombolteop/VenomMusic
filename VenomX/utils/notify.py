
# Centralized error notification to bot owner.
# Uses lazy imports to avoid circular dependency issues.
#

import re
import time
import traceback
from functools import wraps
from html import escape
from pathlib import Path

from pyrogram.enums import ParseMode


# Dedup window: same error message won't be re-sent within this many seconds.
_dedup: dict[str, float] = {}
DEDUP_SECONDS = 120


def _format_error(tag: str, error: Exception, context: str = "") -> tuple[str, str]:
    """Build a rich diagnostics card and a plain-text fallback."""
    from VenomX.utils.rich_msg import pemoji, rich_button, rich_button_row, rich_note

    kind = type(error).__name__
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
    message = str(error).strip()[:650] or kind
    labels = {"vidid": "Track ID", "user": "User ID", "chat": "Chat ID"}
    fields = []
    summary = []
    for line in message.splitlines():
        field = re.fullmatch(r"\s*\*\*([^*\n]+?)\s*[:：]\s*\*\*\s*(.+)", line)
        if field:
            fields.append((field[1], field[2]))
        elif line.strip():
            summary.append(line.strip())

    # Only split at named fields so a query or command can contain spaces.
    parts = re.split(r"(?:^|\s+)([a-zA-Z_]\w*)=", context[:300])
    if parts[0].strip():
        fields.append(("Context", parts[0].strip()))
    for key, value in zip(parts[1::2], parts[2::2]):
        if key != "type" or value != kind:
            fields.append((labels.get(key, key), value))

    title = f"{tag} · {kind}"
    body = f"<h4>{pemoji('⚠')} {escape(title)}</h4>"
    if summary:
        body += rich_note("<br>".join(escape(line) for line in summary))
    if fields:
        rows = "".join(
            f"<tr><td>{escape(key)}</td><td><code>{escape(value)}</code></td></tr>"
            for key, value in fields
        )
        body += f"<table bordered striped compact>{rows}</table>"
    plain = [title, *summary, *(f"{k}: {v}" for k, v in fields)]
    frames = traceback.extract_tb(error.__traceback__, limit=-5)
    if frames:
        trace = "\n".join(f"{Path(f.filename).name}:{f.lineno}  {f.name}" for f in frames)
        body += (f"<details><summary>{pemoji('🔎')} Traceback</summary>"
                 f"<pre>{escape(trace)}</pre></details>")
        plain.extend(["Traceback", trace])
    body += f"<footer>{pemoji('⏱')} {timestamp}</footer>"
    body += rich_button_row(rich_button(f"{pemoji('❌')} Close", "close", style="danger"))
    return body, "\n".join([*plain, timestamp])


async def notify_owner(tag: str, error: Exception, context: str = ""):
    """Send error details to the bot owner via DM. Non-blocking, never raises."""
    try:
        # Lazy import to avoid circular deps
        from config import OWNER_ID
        from VenomX import app

        # Dedup: skip if same error sent recently
        err_type = type(error).__name__
        dedup_key = f"{tag}:{err_type}:{str(error)[:100]}"
        now = time.monotonic()
        if dedup_key in _dedup and now - _dedup[dedup_key] < DEDUP_SECONDS:
            return
        _dedup[dedup_key] = now

        # Clean old dedup entries periodically
        if len(_dedup) > 200:
            stale = [k for k, v in _dedup.items() if now - v > DEDUP_SECONDS * 2]
            for k in stale:
                _dedup.pop(k, None)

        from VenomX.utils.rich_msg import send_rich

        body, plain = _format_error(tag, error, context)

        for owner_id in OWNER_ID:
            try:
                mid = await send_rich(owner_id, body)
            except Exception:
                mid = None
            if not mid:
                try:
                    await app.send_message(owner_id, plain, parse_mode=ParseMode.DISABLED)
                except Exception:
                    pass
    except Exception:
        # Never let notification failure break the bot
        pass


def notify_on_error(tag: str, context: str = ""):
    """Decorator that catches exceptions, notifies owner, then re-raises."""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                try:
                    await notify_owner(tag, e, context)
                except Exception:
                    pass
                raise
        return wrapper
    return decorator
