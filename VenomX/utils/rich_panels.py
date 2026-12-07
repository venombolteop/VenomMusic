# All rights reserved.
#
# Now-playing rich card with a live progress bar.
#
# The card is a TEXT rich message (Bot API 10.3): buttons live in the message
# HTML, so the classic photo card is gone. A background refresher re-renders
# the bar every ~18s straight from db[chat_id][0]["played"] (the 1s tick in
# seeker.timer), so pause/resume/seek stay honest.
#

import asyncio
import re
import time
from html import escape as _esc_url
from weakref import WeakValueDictionary

from VenomX.utils.stream.playback import current

from VenomX import LOGGER
from VenomX.misc import db
from VenomX.utils.inline.play import get_progress_bar
from VenomX.utils.rich_cards import track_url
from VenomX.utils.rich_msg import (
    RichMystic,
    edit_rich,
    get_anchor,
    pemoji,
    rich_note,
    rich_note_lines,
    rich_url_button,
    rich_button,
    rich_button_row,
    rich_esc,
    rich_heading,
    rich_kv,
    rich_img,
    send_rich,
)

_TICK = 18

_panel_content = {}
_edit_locks = WeakValueDictionary()
_menu_page: dict = {}


def mark_panel_closed(chat_id: int, message_id: int) -> None:
    """Stop the refresher when the panel is closed/replaced."""
    _panel_content.pop((chat_id, message_id), None)
    _menu_page.pop((chat_id, message_id), None)


def _bar_style(percentage: float) -> str:
    pct = int(percentage) if percentage else 0
    if pct <= 10:
        return "primary"
    if pct < 25:
        return "success"
    if pct < 40:
        return "danger"
    if pct < 55:
        return "primary"
    if pct < 70:
        return "success"
    if pct < 85:
        return "danger"
    return "primary"


def _ctl_style() -> str:
    # Keep the skip button style stable across periodic panel refreshes.
    return "primary"


def _toggle_button(chat_id: int, playing=None) -> str:
    """Single play/pause toggle — label shows the ACTION next press performs."""
    if playing is None:
        source = current.get(chat_id)
        playing = source is not None and source.started is not None
    if playing:
        return rich_button(
            f"{pemoji('⏸')} ᴘᴀᴜsᴇ",
            callback_data=f"ADMIN Pp|{chat_id}",
            style="danger",
        )
    return rich_button(
        f"{pemoji('▶')} ᴘʟᴀʏ",
        callback_data=f"ADMIN Pp|{chat_id}",
        style="success",
    )


def _rows(chat_id: int, videoid, elapsed: float, total_sec: float, playing: bool = True) -> str:
    try:
        from VenomX.utils.formatters import seconds_to_min

        played_txt = seconds_to_min(int(elapsed or 0))
    except Exception:
        played_txt = "00:00"

    try:
        dur_txt = seconds_to_min(int(total_sec)) if total_sec else "--:--"
    except Exception:
        dur_txt = "--:--"

    pct = (int(elapsed or 0) / total_sec * 100) if total_sec else 0
    bar = get_progress_bar(pct)

    bar_label = f"{pemoji('⏳')} {played_txt} {bar} {dur_txt}"
    rows = rich_button_row(
        rich_button(bar_label, callback_data="GetTimer", style=_bar_style(pct)),
        align="center",
    )

    rows += rich_button_row(
        rich_button(f"{pemoji('🗂')} Qᴜᴇᴜᴇ", callback_data=f"GetQueued {chat_id}|{videoid}", style="success"),
        rich_button(f"{pemoji('➕')} ᴘʟᴀʏʟɪꜱᴛ", callback_data=f"add_playlist {videoid}", style="primary"),
        align="center",
    )
    rows += rich_button_row(
        rich_button(f"{pemoji('⚙')} ᴍᴇɴᴜ", callback_data=f"PanelMarkup {videoid}|{chat_id}", style="primary"),
        rich_button(f"{pemoji('❌')} ᴄʟᴏꜱᴇ", callback_data="close", style="danger"),
        align="center",
    )
    rows += rich_button_row(
        _toggle_button(chat_id, playing),
        rich_button(f"{pemoji('⏩')} sᴋɪᴘ", callback_data=f"ADMIN Skip|{chat_id}", style=_ctl_style()),
        rich_button(f"{pemoji('🛑')} sᴛᴏᴘ", callback_data=f"ADMIN Stop|{chat_id}", style="danger"),
        align="center",
    )
    rows += rich_button_row(
        rich_button(
            f"{pemoji('🗳')} ᴠᴏᴛᴇ-ꜱᴋɪᴘ",
            callback_data=f"VSkip|{chat_id}",
            style="warning",
        ),
        align="center",
    )
    return rows


_SOURCE_STYLE = {
    "Venom Api": "ᴠᴇɴᴏᴍ ᴀᴘɪ",
    "YouTube": "ʏᴏᴜᴛᴜʙᴇ",
    "Telegram": "ᴛᴇʟᴇɢʀᴀᴍ",
    "SoundCloud": "ꜱᴏᴜɴᴅᴄʟᴏᴜᴅ",
    "SaaVn": "ꜱᴀᴀᴠɴ",
}


def _source_label(chat_id: int) -> str:
    """Which pipe is feeding the current track, for the card's "via" footer.

    Precise tags ("Venom Api" vs "YouTube") are written where the stream is
    actually resolved; for entries queued elsewhere the file prefix decides.
    """
    got = db.get(chat_id)
    if not got:
        return "ᴠᴇɴᴏᴍ ᴘʀᴇᴍɪᴜᴍ"
    entry = got[0]
    tag = str(entry.get("source") or "").strip()
    if tag:
        return _SOURCE_STYLE.get(tag, tag)
    arg = str(entry.get("vidid") or "l" + str(entry.get("file") or ""))
    if arg == "telegram" or "telegram" in arg:
        return "ᴛᴇʟᴇɢʀᴀᴍ"
    if "saavn" in arg:
        return "ꜱᴀᴀᴠɴ"
    if "soundcloud" in arg:
        return "ꜱᴏᴜɴᴅᴄʟᴏᴜᴅ"
    if "index_" in arg:
        return "ɪɴᴅᴇx ʟɪɴᴋ"
    if "live_" in arg:
        return "ʏᴏᴜᴛᴜʙᴇ ʟɪᴠᴇ"
    if "vid_" in arg:
        return "ʏᴏᴜᴛᴜʙᴇ"
    return "ᴠᴇɴᴏᴍ ᴘʀᴇᴍɪᴜᴍ"


def _next_html(chat_id: int) -> str:
    """One-line preview of the queued track after the current one.

    Empty queue renders a gentle nudge to add something instead of nothing.
    """
    try:
        got = db.get(chat_id)
        if not got or len(got) < 2:
            return f"<footer>{pemoji('✨')} ᴜᴘ ɴᴇxᴛ: ᴛʜᴇ ǫᴜᴇᴜᴇ ɪꜱ ᴇᴍᴘᴛʏ — ꜱᴇɴᴅ ᴀ ꜱᴏɴɢ</footer>"
        nxt = got[1]
        title = rich_esc(str(nxt.get("title") or "Unknown")[:30])
        dur = str(nxt.get("dur") or "--:--").replace(" ", "")
        # Older queue entries carry pyrogram tg:// mentions the rich renderer
        # strips to raw text; unwrap them so only the name survives.
        by_raw = str(nxt.get("by") or "ᴛʜᴇ ʜᴏꜱᴛ")[:64]
        by = rich_esc(re.sub(r'<a href="tg://user[^"]*">(.*?)</a>', r"\1", by_raw))
        arg = str(nxt.get("vidid") or "")
        if arg not in ("telegram", "soundcloud") and "index_" not in arg and "live_" not in arg and arg:
            link = f'<a href="https://youtu.be/{arg}">{title}</a>'
        else:
            link = title
        return (
            "<table bordered striped compact>"
            f"<tr><td>{pemoji('➡')} <b>ᴜᴘ ɴᴇxᴛ</b></td><td>{link}</td></tr>"
            f"<tr><td>{pemoji('⏱')} <b>ᴅᴜʀᴀᴛɪᴏɴ</b></td><td>{dur}</td></tr>"
            f"<tr><td>{pemoji('👤')} <b>ᴀᴅᴅᴇᴅ ʙʏ</b></td><td>{by}</td></tr>"
            "</table>"
        )
    except Exception:
        return ""


def _body(
    _: dict | None,
    title: str,
    duration_min: str,
    user_name: str,
    thumb=None,
    videoid=None,
    src: str = "",
) -> str:
    body = rich_heading(f'{pemoji("🎧")} ᴠᴇɴᴏᴍ ɴᴏᴡ ᴘʟᴀʏɪɴɢ', level=4)
    thumb_url = str(thumb) if thumb else ""
    if thumb_url.startswith(("http://", "https://")):
        body += rich_img(thumb_url)
    body += "<hr/>"
    # Title links out to the track when it is a servable youtube id.
    title_txt = rich_esc(str(title)[:34])
    if (
        videoid
        and str(videoid) not in ("telegram", "soundcloud")
        and "index_" not in str(videoid)
        and "live_" not in str(videoid)
    ):
        title_txt = f'<a href="https://youtu.be/{videoid}">{title_txt}</a>'
    # Track details as a table: long titles and decorated usernames stop
    # turning the card into a wall of quotes. Only the "playing via" line
    # stays as a centered pull-quote.
    body += (
        "<table bordered striped compact>"
        f"<tr><td>{pemoji('🎵')} <b>ᴛɪᴛʟᴇ</b></td><td>{title_txt}</td></tr>"
        f"<tr><td>{pemoji('⏱')} <b>ᴅᴜʀᴀᴛɪᴏɴ</b></td>"
        f"<td>{rich_esc(duration_min)}</td></tr>"
        f"<tr><td>{pemoji('🎤')} <b>ʀᴇǫᴜᴇꜱᴛᴇᴅ ʙʏ</b></td>"
        f"<td>{rich_esc(user_name)}</td></tr>"
        "</table>"
    )
    body += rich_note(
        f"{pemoji('📡')} <i>ᴘʟᴀʏɪɴɢ ᴠɪᴀ <b>"
        f"{rich_esc(src or 'ᴠᴇɴᴏᴍ ᴘʀᴇᴍɪᴜᴍ')}</b></i>"
    )
    body += rich_button_row(
        rich_url_button(f"{pemoji('💬')} ꜱᴜᴘᴘᴏʀᴛ", "https://t.me/venom_chatting"),
        align="center",
    )
    return body


async def _send_card(chat_id: int, html: str) -> int | None:
    return await send_rich(chat_id, html, reply_to=get_anchor(chat_id))


def _register(chat_id: int, mid: int, videoid, total_sec: float):
    playing = db.get(chat_id)
    if playing:
        playing[0]["mystic"] = RichMystic(chat_id, mid)
        playing[0]["markup"] = "rich"
        playing[0]["rich_mid"] = mid


async def _maxres(videoid, thumb) -> str | None:
    """Prefer a verified YouTube thumbnail; skip dead search/custom URLs."""
    from VenomX.utils.rich_msg import url_ok

    thumb_s = str(thumb or "")
    if thumb_s and "youtube" not in thumb_s and "ytimg" not in thumb_s:
        return thumb
    if not videoid:
        return thumb
    candidate = f"https://img.youtube.com/vi/{videoid}/maxresdefault.jpg"
    fallback = f"https://img.youtube.com/vi/{videoid}/hqdefault.jpg"
    if await url_ok(candidate):
        return candidate
    if thumb and await url_ok(str(thumb)):
        return str(thumb)
    if await url_ok(fallback):
        return fallback
    return thumb


async def spawn_now_playing(
    _,
    chat_id: int,
    videoid,
    title: str,
    duration_min: str,
    user_name: str,
    thumb=None,
) -> int | None:
    """Send the now-playing rich card, register it on the db and start ticking."""
    playing = db.get(chat_id)
    total_sec = playing[0].get("seconds", 0) if playing else 0
    try:
        total_sec = float(total_sec or 0)
    except Exception:
        total_sec = 0
    thumb = await _maxres(videoid, thumb)
    body = _body(_, title, duration_min, user_name, thumb, videoid, src=_source_label(chat_id)) + _next_html(chat_id)
    mid = await _send_card(chat_id, body + _rows(chat_id, videoid, 0, total_sec))
    if not mid:
        return None
    _panel_content[(chat_id, mid)] = (body, videoid, total_sec, time.time())
    _register(chat_id, mid, videoid, total_sec)
    if chat_id < 0:
        # Start-of-stream board bump for the per-chat /hot chart; fire-and-
        # forget so a slow mongo never delays the card.
        asyncio.create_task(_board_bump(chat_id, title))
        # Optional AI fun-fact (one cached AI call per unique song title
        # ever) — fire-and-forget, never blocks or fails the card.
        try:
            from config import config as _cfg

            if getattr(_cfg, "AI_FACTS", False):
                asyncio.create_task(_maybe_fact(chat_id, title))
        except Exception:  # noqa: BLE001
            pass
    asyncio.create_task(
        _ticker(chat_id, mid, videoid, body, _panel_content[(chat_id, mid)])
    )
    return mid


async def _maybe_fact(chat_id: int, title: str) -> None:
    from VenomX.utils.ai import enabled as ai_enabled, tools as ai_tools
    from VenomX.utils.rich_msg import send_note

    try:
        on, _why = await ai_enabled()
        if not on:
            return
        fact = await ai_tools.fun_fact(title)
        if fact:
            await send_note(chat_id, str(fact)[:300], heading="AI Fact")
    except Exception as e:
        LOGGER(__name__).debug(f"AI fun-fact failed for {title[:30]!r}: {e}")


async def _board_bump(chat_id: int, title: str) -> None:
    from VenomX.utils.database import count_track_play

    try:
        await count_track_play(chat_id, title)
    except Exception as e:
        LOGGER(__name__).warning(f"/hot board bump failed for {chat_id}: {e}")


async def _ticker(chat_id: int, mid: int, videoid, body: str, snapshot: tuple) -> None:
    key = (chat_id, mid)
    total = float(snapshot[2] or 0)
    last_html = None
    failures = 0
    lock = _edit_locks.setdefault(key, asyncio.Lock())
    while _panel_content.get(key) is snapshot:
        await asyncio.sleep(_TICK)
        async with lock:
            if _panel_content.get(key) is not snapshot:
                return
            queue = db.get(chat_id)
            source = current.get(chat_id)
            if not source or not queue or queue[0].get("rich_mid") != mid:
                mark_panel_closed(chat_id, mid)
                return
            if key in _menu_page:
                last_html = None
                continue
            # Live streams have no finite progress bar. Paused clocks stay fixed.
            elapsed = min(int(source.position()), total) if total else 0
            html = body + _rows(chat_id, videoid, elapsed, total, playing=source.started is not None)
            if html == last_html:
                continue
            if await edit_rich(chat_id, mid, html):
                last_html = html
                failures = 0
            else:
                failures += 1
                if failures >= 3:
                    LOGGER(__name__).warning("Player card edits failed chat=%s mid=%s", chat_id, mid)
                    mark_panel_closed(chat_id, mid)
                    return


async def refresh_after_toggle(chat_id: int, message_id: int, paused: bool) -> bool:
    """Re-render after a play/pause toggle, honouring an open menu page."""
    page = _menu_page.get((chat_id, message_id))
    if page is not None:
        playing = db.get(chat_id)
        videoid = playing[0].get("vidid") if playing else None
        return await show_menu(None, chat_id, message_id, videoid, page)
    return await refresh_panel(chat_id, message_id, paused)


async def refresh_panel(chat_id: int, message_id: int, paused: bool = False) -> bool:
    """Re-render the panel after pause/seek/state changes."""
    playing = db.get(chat_id)
    if not playing:
        return False
    if (chat_id, message_id) in _menu_page:
        return True
    cached = _panel_content.get((chat_id, message_id))
    videoid = playing[0].get("vidid")
    total_sec = playing[0].get("seconds") or 0
    title = (playing[0].get("title") or "").title()
    duration_min = playing[0].get("dur") or "--:--"
    user_name = playing[0].get("by") or "venom"
    body = (
        cached[0]
        if cached
        else _body(None, title, duration_min, user_name, videoid=videoid, src=_source_label(chat_id))
        + _next_html(chat_id)
    )
    played = float(playing[0].get("played", 0) or 0)
    return await edit_rich(
        chat_id, message_id, body + _rows(chat_id, videoid, played, total_sec, playing=not paused)
    )


async def replace_panel(chat_id: int, message_id: int, text: str, *, entry=None) -> bool:
    """Stop live updates and replace the player with its final status."""
    mark_panel_closed(chat_id, message_id)
    async with _edit_locks.setdefault((chat_id, message_id), asyncio.Lock()):
        if text == "Playback ended.":
            body = rich_heading(f"{pemoji('🎧')} Playback ended", level=3)
            if entry and entry.get("title"):
                title = rich_esc(entry["title"])
                url = track_url(entry)
                if url:
                    title = f'<a href="{_esc_url(str(url), quote=True)}">{title}</a>'
                body += rich_note(f"{pemoji('🎵')} <b>{title}</b>")
                if entry.get("dur"):
                    body += rich_note(f"{pemoji('⏱')} {rich_esc(entry['dur'])}")
            body += rich_note(f"{pemoji('✨')} Queue complete. Send /play to start another track.")
            body += rich_button_row(rich_button(f"{pemoji('❌')} Close", "close", style="danger"))
        else:
            body = f"<p>{rich_esc(text)}</p>"
        return await edit_rich(chat_id, message_id, body)


async def snapshot_card(chat_id: int) -> int | None:
    """Re-send an up-to-date now-playing card without touching the live panel.

    Used by the mirror command (/player): the active panel keeps ticking,
    this is a read-only copy built straight from db state.
    """
    playing = db.get(chat_id)
    if not playing:
        return None
    videoid = playing[0].get("vidid")
    try:
        total_sec = float(playing[0].get("seconds") or 0)
    except Exception:
        total_sec = 0
    title = (playing[0].get("title") or "Unknown").title()
    duration_min = playing[0].get("dur") or "--:--"
    user_name = playing[0].get("by") or "venom"
    thumb = await _maxres(videoid, None)
    body = _body(None, title, duration_min, user_name, thumb, videoid, src=_source_label(chat_id)) + _next_html(chat_id)
    played = float(playing[0].get("played", 0) or 0)
    return await _send_card(chat_id, body + _rows(chat_id, videoid, played, total_sec))


def notice_html(heading: str, body_text: str = "", thumb=None, rows=None) -> str:
    """Build a notice body: structured rows become a table, not a quote wall."""
    html = rich_heading(f"{pemoji('🎵')} {rich_esc(heading)}", level=4)
    if thumb:
        html += rich_img(thumb)
    if rows:
        html += "<table bordered striped compact>"
        for emoji, label, value in rows:
            html += (
                f"<tr><td>{pemoji(emoji)} <b>{rich_esc(label)}</b></td>"
                f"<td>{value}</td></tr>"
            )
        html += "</table>"
    elif body_text:
        html += rich_note_lines(body_text)
    return html


async def notice_card(
    _,
    chat_id: int,
    heading: str,
    body_text: str,
    thumb=None,
    rows=None,
) -> int | None:
    """Small rich notice card (added-to-queue, playlist done, etc.).

    Pass ``rows`` as ``(emoji, label, value_html)`` tuples whenever the notice
    has structured data — that renders as a table instead of stacking a quote
    for every line. ``body_text`` remains the fallback for free-form notices.
    """
    html = notice_html(heading, body_text, thumb, rows)
    html += rich_button_row(
        rich_button(f"{pemoji('❌')} ᴄʟᴏꜱᴇ", callback_data="close", style="danger"),
        align="center",
    )
    return await _send_card(chat_id, html)


async def _ensure_body(_, chat_id: int, mid: int, videoid) -> tuple[str, float]:
    """Cached card body, or a rebuild from db (restart-surviving panels)."""
    cached = _panel_content.get((chat_id, mid))
    if cached:
        return cached[0], cached[2]
    playing = db.get(chat_id)
    total_sec = 0.0
    title, duration_min, user_name = "Unknown", "--:--", "venom"
    if playing:
        try:
            total_sec = float(playing[0].get("seconds") or 0)
        except Exception:
            total_sec = 0
        title = (playing[0].get("title") or "Unknown").title()
        duration_min = playing[0].get("dur") or "--:--"
        user_name = playing[0].get("by") or "venom"
    thumb = await _maxres(videoid, None)
    return _body(_, title, duration_min, user_name, thumb, videoid, src=_source_label(chat_id)) + _next_html(chat_id), total_sec


async def show_menu(_, chat_id: int, mid: int, videoid, page: int) -> bool:
    """Open a menu page on the rich panel; False if the message is not rich."""
    body, _t = await _ensure_body(_, chat_id, mid, videoid)
    ok = await edit_rich(chat_id, mid, body + menu_pages_rows(_, videoid, chat_id, page))
    if ok:
        _menu_page[(chat_id, mid)] = page
    return ok


async def show_main(chat_id: int, mid: int, videoid, playing: bool = True) -> bool:
    """Leave the menu and re-render the main progress rows."""
    body, total_sec = await _ensure_body(None, chat_id, mid, videoid)
    played = 0.0
    cur = db.get(chat_id)
    if cur:
        played = float(cur[0].get("played", 0) or 0)
    ok = await edit_rich(
        chat_id, mid, body + _rows(chat_id, videoid, played, total_sec, playing=playing)
    )
    if ok:
        _menu_page.pop((chat_id, mid), None)
    return ok


def menu_pages_rows(_, videoid, chat_id: int, page: int) -> str:
    """The 3-page player menu (controls / volume+shuffle / seek) as rich rows."""
    yellow = f"Pages Back|{page}|{videoid}|{chat_id}"
    fuzzy = f"MainMarkup {videoid}|{chat_id}"
    nav = rich_button_row(
        rich_button(f"{pemoji('⬅')} ᴘʀᴇᴠ", callback_data=f"Pages Back|{page}|{videoid}|{chat_id}", style="primary"),
        rich_button(f"{pemoji('🚀')} ʙᴀᴄᴋ", callback_data=fuzzy, style="primary"),
        rich_button(f"{pemoji('➡')} ɴᴇxᴛ", callback_data=f"Pages Forw|{page}|{videoid}|{chat_id}", style="primary"),
        align="center",
    )
    if page == 0:
        rows = (
            rich_button_row(_toggle_button(chat_id))
            + rich_button_row(
                rich_button(f"{pemoji('⏩')} sᴋɪᴘ", callback_data=f"ADMIN Skip|{chat_id}", style=_ctl_style()),
                rich_button(f"{pemoji('🛑')} sᴛᴏᴘ", callback_data=f"ADMIN Stop|{chat_id}", style="danger"),
            )
            + rich_button_row(
                rich_button(f"{pemoji('🔁')} ʀᴇᴘʟᴀʏ", callback_data=f"ADMIN Loop|{chat_id}", style="success"),
            )
        )
    elif page == 1:
        rows = (
            rich_button_row(
                rich_button(f"{pemoji('🔇')} ᴍᴜᴛᴇ", callback_data=f"ADMIN Mute|{chat_id}", style="primary"),
                rich_button(f"{pemoji('🔊')} ᴜɴᴍᴜᴛᴇ", callback_data=f"ADMIN Unmute|{chat_id}", style="success"),
            )
            + rich_button_row(
                rich_button(f"{pemoji('🎲')} ꜱʜᴜꜰꜰʟᴇ", callback_data=f"ADMIN Shuffle|{chat_id}", style="danger"),
                rich_button(f"{pemoji('🔁')} ʟᴏᴏᴘ", callback_data=f"ADMIN Loop|{chat_id}", style="primary"),
            )
        )
    else:
        rows = (
            rich_button_row(
                rich_button(f"{pemoji('◀')} 10ꜱ ʙᴀᴄᴋ", callback_data=f"ADMIN 1|{chat_id}", style="primary"),
                rich_button(f"{pemoji('⏩')} 10ꜱ ғᴏʀᴡᴀʀᴅ", callback_data=f"ADMIN 2|{chat_id}", style="primary"),
            )
            + rich_button_row(
                rich_button(f"{pemoji('◀')} 30ꜱ ʙᴀᴄᴋ", callback_data=f"ADMIN 3|{chat_id}", style="primary"),
                rich_button(f"{pemoji('⏩')} 30ꜱ ғᴏʀᴡᴀʀᴅ", callback_data=f"ADMIN 4|{chat_id}", style="primary"),
            )
        )
    return rows + nav

async def reattach_from_db(_, chat_id: int, mid: int) -> bool:
    """Rebuild the now-playing panel on an existing message and restart the ticker."""
    playing = db.get(chat_id)
    if not playing:
        return False
    videoid = playing[0].get("vidid")
    try:
        total_sec = float(playing[0].get("seconds") or 0)
    except Exception:
        total_sec = 0
    title = (playing[0].get("title") or "").title()
    duration_min = playing[0].get("dur") or "--:--"
    user_name = playing[0].get("by") or "venom"
    thumb = await _maxres(videoid, None)
    body = _body(_, title, duration_min, user_name, thumb, videoid, src=_source_label(chat_id)) + _next_html(chat_id)
    played = float(playing[0].get("played", 0) or 0)
    ok = await edit_rich(chat_id, mid, body + _rows(chat_id, videoid, played, total_sec))
    if ok:
        _menu_page.pop((chat_id, mid), None)
        _panel_content[(chat_id, mid)] = (body, videoid, total_sec, time.time())
        _register(chat_id, mid, videoid, total_sec)
        asyncio.create_task(
            _ticker(chat_id, mid, videoid, body, _panel_content[(chat_id, mid)])
        )
    return ok
