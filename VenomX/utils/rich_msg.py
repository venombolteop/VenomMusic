# VenomX rich message helper — Bot API 10.3 rich messages, all MTProto.
#
# Everything goes through the bot's pyroblack client: send_rich_message,
# messages.EditMessage with rich_message, delete_messages. Native MTProto
# edits keep premium-emoji document entities alive (the HTTP Bot API strips
# them back to plain emoji on edit); callback updates still arrive through
# the client's normal handlers.

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from pathlib import Path

import httpx
from pyrogram import ContinuePropagation
from pyrogram.types import LinkPreviewOptions

from VenomX.utils.premium import _DB_EMOJI_FALLBACK

import logging

log = logging.getLogger(__name__)

_EMOJI_DB_PATH = Path(
    os.environ.get(
        "PREMIUM_EMOJI_DB",
        os.path.join(os.path.dirname(__file__), "smart_emoji_db.json"),
    )
)
try:
    _EMOJI_DB = json.loads(_EMOJI_DB_PATH.read_text(encoding="utf-8"))
except FileNotFoundError:
    # Same graceful degradation as premium.load_db(): panels fall back to
    # plain unicode emojis when the premium emoji database is not installed.
    _EMOJI_DB = {}

# Emojis used across the panels that are missing from the DB, mapped to
# verified equivalents whose ids ARE in the DB (play/pause/stop/nav icons).
_RICH_EMOJI_FALLBACK = _DB_EMOJI_FALLBACK


def pemoji(em: str) -> str:
    """Wrap an emoji in a premium custom emoji tag when the DB has one."""
    cid = pick_id(em)
    if not cid:
        return em
    return f'<tg-emoji emoji-id="{cid}">{em}</tg-emoji>'


_CHOSEN: dict = {}


def pick_id(em: str) -> str | None:
    key = em.replace("\ufe0f", "")
    if key in _CHOSEN:
        return _CHOSEN[key]
    ids = (_EMOJI_DB.get(key) or {}).get("ids") or []
    cid = None
    if ids:
        cid = ids[0]
    else:
        fb = _RICH_EMOJI_FALLBACK.get(key)
        if fb:
            ids = (_EMOJI_DB.get(fb) or {}).get("ids") or []
            if ids:
                cid = ids[0]
    _CHOSEN[key] = cid
    return cid


def rich_esc(text: str) -> str:
    """HTML-escape text but keep the tags rich messages understand.

    Mentions arrive as full <a href="tg://user?id=…">…</a> fragments inside
    lang strings and user names; escaping those wholesale broke links and
    showed raw markup, so safe tags pass through untouched.
    """
    raw = str(text)
    out = []
    last = 0
    for m in _TAG_KEEP_RE.finditer(raw):
        out.append(str(raw[last:m.start()]).replace("&", "&amp;")
                   .replace("<", "&lt;").replace(">", "&gt;"))
        tag = m.group(0)
        out.append(not_hm(tag))
        last = m.end()
    out.append(str(raw[last:]).replace("&", "&amp;")
               .replace("<", "&lt;").replace(">", "&gt;"))
    return "".join(out)


def not_hm(tag: str) -> str:
    """Normalise one allowed tag: quote bare href values."""
    fixed = re.sub(r'href=([^"\' >][^ >]*)', r'href="\1"', tag)
    return fixed


def rich_user_link(user) -> str:
    """A render-safe user reference for rich messages and queue tags.

    Telegram's pyrogram mention is an <a href="tg://user…"> fragment, which
    rich-message rendering strips — the raw tag leaks as text on the
    now-playing card. Names must link to the t.me profile instead, or
    stay plain text when the user has no username.
    """
    try:
        name = rich_esc(user.first_name or "ᴜɴᴋɴᴏᴡɴ")
        username = getattr(user, "username", None)
        if username:
            return f'<a href="https://t.me/{rich_esc(username)}">{name}</a>'
        return name
    except Exception:
        return "ᴜɴᴋɴᴏᴡɴ"


def rich_heading(text: str, level: int = 4) -> str:
    return f"<h{level}>{text}</h{level}>"


def rich_img(url: str) -> str:
    """An <img> tag — or "" when the URL is missing/not a remote http(s) one.

    A dead or malformed URL here used to fail the WHOLE rich card
    (send_rich_message raises and the card was silently dropped), so junk
    values are dropped before they ever reach Telegram.
    """
    u = str(url or "").strip()
    if not u.startswith(("http://", "https://")):
        return ""
    return f'<img src="{u}"/>'


def rich_button(text: str, callback_data: str = "", style: str = "primary") -> str:
    return (
        f'<tg-button type="callback_data" style="{style}" '
        f'data="{callback_data}">{text}</tg-button>'
    )


def rich_url_button(text: str, url: str, style: str = "primary") -> str:
    return f'<tg-button type="url" style="{style}" url="{url}">{text}</tg-button>'


def rich_switch_button(text: str, query: str, style: str = "primary") -> str:
    return (
        f'<tg-button type="switch_inline_query_current_chat" style="{style}" '
        f'query="{query}">{text}</tg-button>'
    )


def rich_button_row(*buttons: str, align: str = "") -> str:
    """Row of rich buttons; optional align: left / center / right."""
    open_attr = f' align="{align}"' if align else ""
    return f"<tg-button-row{open_attr}>" + "".join(buttons) + "</tg-button-row>"


def rich_note(text: str) -> str:
    """Render inline rich text as a centered, italic Telegram pull quote."""
    return f"<aside><i>{text}</i></aside>"


def rich_note_lines(text: str) -> str:
    """Give each nonempty line of a command guide or notice its own quote."""
    notes = []
    for line in text.splitlines():
        if line.strip():
            content = rich_md(line.strip())
            if "<tg-emoji" not in content and not _EMOJI_RE.search(content):
                content = f"{pemoji('💫')} {content}"
            notes.append(rich_note(content))
    return "".join(notes)


def rich_kv(label: str, value) -> str:
    """One 'key: value' line with a highlighted value."""
    return f"{str(label)} <mark>{str(value)}</mark>"


def _ctl(emoji: str, label: str, callback: str, style: str, default_label: str = "") -> str:
    text = label or default_label
    return rich_button(f"{pemoji(emoji)} {text}", callback_data=callback, style=style)


def btn_play(label: str, callback: str) -> str:
    return _ctl("▶", label, callback, "success", "ᴘʟᴀʏ")


def btn_pause(label: str, callback: str) -> str:
    return _ctl("⏸", label, callback, "primary", "ᴘᴀᴜsᴇ")


def btn_skip(label: str, callback: str) -> str:
    return _ctl("⏩", label, callback, "primary", "sᴋɪᴘ")


def btn_stop(label: str, callback: str) -> str:
    return _ctl("🛑", label, callback, "danger", "sᴛᴏᴘ")


def btn_close(label: str, callback: str = "close") -> str:
    return _ctl("❌", label, callback, "danger", "ᴄʟᴏsᴇ")


def btn_back(label: str, callback: str) -> str:
    return _ctl("🚀", label, callback, "primary", "ʙᴀᴄᴋ")


def btn_loop(label: str, callback: str) -> str:
    return _ctl("🔁", label, callback, "primary", "ʟᴏᴏᴘ")


def btn_seek(label: str, callback: str) -> str:
    return _ctl("🎚", label, callback, "primary")


def btn_on(label: str, callback: str) -> str:
    return _ctl("✅", label, callback, "success")


def btn_off(label: str, callback: str) -> str:
    return _ctl("❌", label, callback, "danger")


# One httpx client, but only for non-Telegram HEAD checks (cover URLs).
_IMG_HTTP = httpx.AsyncClient(
    timeout=httpx.Timeout(30.0),
    limits=httpx.Limits(max_keepalive_connections=8),
)


async def send_audio(chat_id: int, filepath: str, caption: str = "",
                     thumb: str | None = None, title: str = "",
                     performer: str = "", duration: int = 0):
    """Upload a song file via the pyroblack client; returns the Message."""
    return await _client().send_audio(
        chat_id=chat_id,
        audio=filepath,
        caption=caption,
        title=title or None,
        performer=performer or None,
        duration=duration or 0,
        thumb=thumb,
    )


async def send_video(chat_id: int, filepath: str, caption: str = "",
                     duration: int = 0, width: int = 0, height: int = 0,
                     thumb: str | None = None, streaming: bool = True):
    """Upload a video file via the pyroblack client; returns the Message."""
    return await _client().send_video(
        chat_id=chat_id,
        video=filepath,
        caption=caption,
        duration=duration or 0,
        width=width or 0,
        height=height or 0,
        supports_streaming=streaming,
        thumb=thumb,
    )



_TAG_KEEP_RE = re.compile(
    r"(<a\s+(?:href\s*=\s*(?:\"|')?[^ >]*(?:\"|')?)?[^>]*>"
    r"|</a>|<b>|</b>|<i>|</i>|<u>|</u>|<s>|</s>|<em>|</em>|<strong>|</strong>"
    r"|<code>|</code>|<pre(?:\s[^>]*)?>|</pre>|<br\s*/?>"
    r"|<blockquote>|</blockquote>|<tg-emoji[^>]*>|</tg-emoji>)"
)

def rich_md(text: str) -> str:
    """Escape markdown-ish help text and convert **bold** / `code` to HTML."""
    esc = rich_esc(text)
    esc = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", esc, flags=re.DOTALL)
    esc = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", esc)
    return esc


_EMOJI_SORTED = sorted((_EMOJI_DB.keys()), key=len, reverse=True)
_EMOJI_RE = re.compile("|".join(map(re.escape, _EMOJI_SORTED)) or r"(?!)")


_CODE_SEG_RE = re.compile(r"(<pre\b.*?</pre>|<code\b.*?</code>)", re.DOTALL)
_TEXT_BLOCK_RE = re.compile(r"<(p|blockquote|aside|footer)\b[^>]*>(.*?)</\1>", re.DOTALL)


def _protect_code(html: str):
    """Swap <code>/<pre> blocks for placeholders so passes can skip them."""
    stash = []

    def _keep(m):
        stash.append(m.group(0))
        return f"\x00CODE{len(stash) - 1}\x00"

    return _CODE_SEG_RE.sub(_keep, html), stash


def _restore_code(html: str, stash) -> str:
    for i, block in enumerate(stash):
        html = html.replace(f"\x00CODE{i}\x00", block)
    return html


def _nl_fix(html: str) -> str:
    """Make newlines visible inside text blocks while preserving code and markup."""
    html, stash = _protect_code(html)

    def replace_breaks(block):
        parts = re.split(r"(<[^>]+>)", block[0])
        for i in range(0, len(parts), 2):
            parts[i] = re.sub(r"\r\n?|\n", "<br>", parts[i])
        return "".join(parts)

    return _restore_code(_TEXT_BLOCK_RE.sub(replace_breaks, html), stash)


def _protect_custom_emojis(html: str):
    """Keep existing custom-emoji entities intact during visible-text emoji conversion."""
    stash = []

    def _keep(m):
        stash.append(m.group(0))
        return f"\x00EMOJI{len(stash) - 1}\x00"

    protected = re.sub(
        r"(<tg-emoji\b[^>]*>.*?</tg-emoji>"
        r"|<img\s+src=\"tg://emoji\?id=\d+\"[^>]*/?>)",
        _keep, html, flags=re.DOTALL)
    return protected, stash


def _restore_custom_emojis(html: str, stash) -> str:
    for i, tag in enumerate(stash):
        html = html.replace(f"\x00EMOJI{i}\x00", tag)
    return html


def _beautify(html: str) -> str:
    """Post-process: leftover **bold**, `code`, and premium-emoji pass.

    Every emoji char that has a DB id anywhere in visible text is upgraded to
    its premium custom-emoji tag, so panels never ship plain emoji.
    """
    html, emoji_stash = _protect_custom_emojis(html)
    html, stash = _protect_code(html)
    html = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html, flags=re.DOTALL)
    html = re.sub(r"__(.+?)__", r"<i>\1</i>", html, flags=re.DOTALL)
    html = re.sub(r"--(.+?)--", r"<u>\1</u>", html, flags=re.DOTALL)
    html = re.sub(r"~~(.+?)~~", r"<s>\1</s>", html, flags=re.DOTALL)
    html = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", html)

    def _swap(m):
        cid = pick_id(m.group(0))
        if not cid:
            return m.group(0)
        return f'<tg-emoji emoji-id="{cid}">{m.group(0)}</tg-emoji>'

    # Replace emoji only in visible text, never inside HTML tags/attributes.
    # Splitting around tags also preserves any existing <img src="tg://emoji..."/>.
    parts = re.split(r"(<[^>]*>)", html)
    for i in range(0, len(parts), 2):
        parts[i] = _EMOJI_RE.sub(_swap, parts[i])
    html = "".join(parts)
    html = _restore_code(html, stash)
    html = _restore_custom_emojis(html, emoji_stash)
    return _nl_fix(html)


async def url_ok(url: str) -> bool:
    """HEAD-check an image URL (best effort — assumes yes on any failure)."""
    try:
        resp = await _IMG_HTTP.head(url)
        return resp.status_code == 200
    except Exception:
        return True


def md_to_rich(md: str) -> str:
    """Model markdown into rich-HTML blocks (headings/lists/code/quotes).

    The plugins that show free-form model output call this instead of wrapping
    everything in <p>, so the reply renders with Telegram's native Structures
    instead of one flat paragraph.
    """
    lines = md.splitlines()
    out: list[str] = []
    para: list[str] = []

    def flush_para() -> None:
        if para:
            out.append("<p>" + "<br>".join(rich_esc(x) for x in para) + "</p>")
            para.clear()

    i = 0
    in_code = False
    code: list[str] = []
    lang = ""
    while i < len(lines):
        s = lines[i].strip()
        if s.startswith("```"):
            if in_code:
                body = rich_esc("\n".join(code))
                out.append(f"<pre><code class=\"language-{rich_esc(lang)}\">{body}</code></pre>" if lang else f"<pre>{body}</pre>")
                code, lang = [], ""
                in_code = False
            else:
                in_code = True
                lang = s[3:].strip()
            i += 1
            continue
        if in_code:
            code.append(lines[i])
            i += 1
            continue
        if not s:
            flush_para()
            i += 1
            continue
        if s in ("---", "***", "___"):
            flush_para()
            out.append("<hr/>")
            i += 1
            continue
        hash_n = len(s) - len(s.lstrip("#"))
        if 1 <= hash_n <= 6 and s[hash_n:hash_n + 1] == " ":
            flush_para()
            out.append(f"<h4>{rich_esc(s[hash_n + 1:].strip())}</h4>")
            i += 1
            continue
        if s.startswith(("- ", "* ", "• ")):
            flush_para()
            items: list[str] = []
            while i < len(lines):
                t = lines[i].strip()
                if t.startswith(("- ", "* ", "• ")):
                    items.append(t[2:])
                    i += 1
                else:
                    break
            out.append("<ul>" + "".join(f"<li>{rich_esc(x)}</li>" for x in items) + "</ul>")
            continue
        numbered = re.match(r"^(\d+)[.)]\s+(.*)$", s)
        if numbered:
            flush_para()
            items2: list[str] = []
            while i < len(lines):
                m2 = re.match(r"^(\d+)[.)]\s+(.*)$", lines[i].strip())
                if m2:
                    items2.append(m2.group(2))
                    i += 1
                else:
                    break
            out.append("<ol>" + "".join(f"<li>{rich_esc(x)}</li>" for x in items2) + "</ol>")
            continue
        if s.startswith(">"):
            flush_para()
            buf = [s[1:].strip()]
            while i + 1 < len(lines) and lines[i + 1].strip().startswith(">"):
                i += 1
                buf.append(lines[i].strip()[1:].strip())
            quote = rich_esc("\n".join(buf))
            out.append(f"<blockquote>{quote}</blockquote>")
            i += 1
            continue
        para.append(lines[i])
        i += 1
    flush_para()
    return "\n".join(out)


def _client():
    """The bot's MTProto client, once pyroblack rich methods are the path."""
    from VenomX import app as app_client

    return app_client


import time

# Dead image protection: one un-fetchable remote <img> makes Telegram reject
# the whole rich card, so known-bad URLs are dropped up front and, if a send/
# edit still fails while the HTML carries images, it is retried once without
# them (tg://emoji imgs are custom-emoji entities and are never touched).
_IMG_TAG_RE = re.compile(r'<img\s+src="((?!tg://)[^"]*)"[^>]*>')
_BAD_IMG: dict[str, float] = {}
_IMG_TTL = 1800  # 30 min — a URL may come back, keep re-checking after that.

# Some messages (old panels, chats where Telegram upgraded the rich message)
# reject EVERY edit that carries a remote <img> — each ticker tick then
# burned one failed invoke + one stripped retry and spammed the log ~200
# times/hour. After the first stripped-retry lands for a mid, remember it
# and pre-strip images for that message's later edits.
_IMG_BROKEN_MIDS: dict[tuple[int, int], float] = {}
_IMG_MID_TTL = 3600  # 1h — a message may get a fresh body with a new image.


def _mid_imgs_broken(chat_id: int, message_id: int) -> bool:
    exp = _IMG_BROKEN_MIDS.get((int(chat_id), int(message_id)))
    if exp is None:
        return False
    if exp <= time.time():
        _IMG_BROKEN_MIDS.pop((int(chat_id), int(message_id)), None)
        return False
    return True


def _mark_mid_imgs_broken(chat_id: int, message_id: int) -> None:
    key = (int(chat_id), int(message_id))
    # keep the dict small: drop everything expired on the way in
    now = time.time()
    for k in [k for k, exp in _IMG_BROKEN_MIDS.items() if exp <= now]:
        _IMG_BROKEN_MIDS.pop(k, None)
    _IMG_BROKEN_MIDS[key] = now + _IMG_MID_TTL


def _img_urls(html: str) -> list[str]:
    """Remote (non-tg://) image URLs inside the html."""
    return _IMG_TAG_RE.findall(html)


def _strip_imgs(html: str) -> str:
    """Remove every remote <img> tag; tg://emoji tags survive untouched."""
    return _IMG_TAG_RE.sub("", html)


def _mark_bad_imgs(html: str) -> None:
    """Blacklist the remote image urls found in html for _IMG_TTL."""
    exp = time.time() + _IMG_TTL
    for url in _IMG_TAG_RE.findall(html):
        _BAD_IMG[url] = exp


def _drop_bad_imgs(html: str) -> str:
    """Drop <img> tags whose URL is blacklisted; expired entries are pruned."""
    if not _BAD_IMG:
        return html
    now = time.time()
    for url in [u for u, exp in _BAD_IMG.items() if exp <= now]:
        _BAD_IMG.pop(url, None)
    if not _BAD_IMG:
        return html
    return _IMG_TAG_RE.sub(
        lambda m: "" if m.group(1) in _BAD_IMG else m.group(0), html
    )


# Per-chat reply anchor: Telegram strips custom emoji when a standalone
# rich message is edited (tdlib/telegram-bot-api#904) — edits keep them as
# long as the message was originally sent as a reply. Cards and status
# messages always carry one, so every later edit stays premium.
_ANCHORS: dict[int, tuple[int, float]] = {}


def set_anchor(chat_id: int, message_id: int | None) -> None:
    if message_id:
        _ANCHORS[chat_id] = (int(message_id), time.time())


def get_anchor(chat_id: int) -> int | None:
    entry = _ANCHORS.get(chat_id)
    if not entry:
        return None
    mid, ts = entry
    if time.time() - ts > 21600:
        _ANCHORS.pop(chat_id, None)
        return None
    return mid


def forget_anchor(chat_id: int, message_id: int | None) -> None:
    """Drop the chat's anchor, but only if it is exactly this message id.

    Every caller that deletes a card/anchor outside delete_msg must use this
    so the next send does not reply to a dead message (Telegram then strips
    the premium emoji from the whole card).
    """
    if message_id is None:
        return
    entry = _ANCHORS.get(chat_id)
    if entry and int(entry[0]) == int(message_id):
        _ANCHORS.pop(chat_id, None)


async def _msg_alive(chat_id: int, mid: int) -> bool:
    """Is this message still there? False only on a definitive miss.

    Any client/API hiccup answers True — a stale-but-alive reply beats a
    pointless temp anchor round-trip.
    """
    try:
        res = await _client().get_messages(chat_id, int(mid))
        if isinstance(res, (list, tuple)):
            res = res[0] if res else None
        if res is None:
            return False
        if getattr(res, "empty", False):
            return False
        return True
    except Exception:  # noqa: BLE001
        return True


async def _anchor_updater(client, message):
    try:
        if message.chat is not None and message.id:
            set_anchor(message.chat.id, message.id)
    except Exception:  # noqa: BLE001
        pass
    raise ContinuePropagation


def register_anchor_hook(app) -> None:
    """Keep a per-chat reply anchor from every incoming message.

    Telegram strips custom emoji when a standalone rich message is edited
    (tdlib/telegram-bot-api#904); edits keep them if the message was first
    sent as a reply. Every card/status send then replies to the last
    message we saw in that chat, so its later edits stay premium.
    """
    from pyrogram.handlers import MessageHandler

    app.add_handler(MessageHandler(_anchor_updater), group=-200)


def _mid_from_updates(exc):
    """Message id out of the raw Updates that pyroblack failed to parse."""
    tb = exc.__traceback__
    r = None
    while tb is not None:
        if tb.tb_frame.f_code.co_name == "send_rich_message":
            r = tb.tb_frame.f_locals.get("r")
        tb = tb.tb_next
    if r is None:
        return None
    mid = getattr(r, "id", None)
    if isinstance(mid, int):
        return mid
    ups = getattr(r, "updates", None)
    if ups is not None and not isinstance(ups, (list, tuple)):
        ups = getattr(ups, "updates", None) or []
    for u in ups or []:
        mid = getattr(getattr(u, "message", None), "id", None)
        if isinstance(mid, int):
            return mid
        # Bot sendMessage replies carry Updates(updateMessageID): the id
        # sits directly on the UpdateMessageID entry, no message payload.
        mid = getattr(u, "id", None)
        if isinstance(mid, int):
            return mid
    return None


async def send_rich(
    chat_id: int, html: str, reply_markup=None, reply_to: int | None = None
) -> int | None:
    """Send a rich message via the inbuilt pyroblack method.

    reply_to keeps the card a reply — Telegram strips custom emoji when a
    standalone rich message is edited in groups (tdlib#904), so cards
    should always carry an anchor.
    """
    from pyrogram.errors import RPCError
    from pyrogram.types import InputRichMessage, ReplyParameters

    # Telegram strips custom emoji when a standalone rich message is edited
    # in groups (tdlib#904). Replies keep them — even to a message that was
    # deleted right after. So every send defaults to answering the chat's
    # last anchor, and when no anchor was ever seen it mints a temporary
    # one and deletes it again as soon as the card is out.
    if reply_to is None:
        reply_to = get_anchor(chat_id)
    anchor_alive: bool | None = None
    if reply_to is not None:
        anchor_alive = await _msg_alive(chat_id, reply_to)
        if not anchor_alive:
            # The anchor was deleted under us (commanddelete, moderation bot,
            # close button…): replying to a dead message strips premium emoji,
            # so forget it and let the temp-anchor path mint a fresh one.
            forget_anchor(chat_id, reply_to)
            reply_to = None
    temp_anchor = None
    if not reply_to:
        try:
            temp_anchor = await _client().send_message(chat_id, "🎵")
            reply_to = temp_anchor.id
        except Exception:  # noqa: BLE001
            reply_to = None
    try:
        kwargs = {}
        if reply_markup is not None:
            kwargs["reply_markup"] = reply_markup
        if reply_to:
            kwargs["reply_parameters"] = ReplyParameters(message_id=int(reply_to))
        html = _promote_plain(html)
        bhtml = _beautify(_drop_bad_imgs(html))
        log.info(
            "[rich send] chat=%s anchor=%s%s%s emoji_tags=%s",
            chat_id, reply_to,
            " (temp)" if temp_anchor else "",
            " (alive)" if anchor_alive else " (fresh)",
            bhtml.count("<tg-emoji"),
        )
        if os.environ.get("RICH_DEBUG_DUMP", "").lower() in ("1", "true", "yes"):
            try:
                import time as _t

                with open(f"/tmp/rich_send_{int(chat_id)}_{int(_t.time())}.html", "w") as _f:
                    _f.write(bhtml)
            except Exception:  # noqa: BLE001
                pass
        try:
            msg = await _client().send_rich_message(
                chat_id, InputRichMessage(html=bhtml), **kwargs
            )
        except AttributeError:
            raise  # pyroblack recovery below — never re-send (dupe)
        except Exception:
            if not _IMG_TAG_RE.search(bhtml):
                raise
            # One un-fetchable <img> kills the whole card: retry once without
            # the images; if that lands, blacklist the dead urls.
            log.warning(
                "[rich send] failed with <img> tags — retrying stripped (chat=%s)",
                chat_id,
            )
            stripped = _beautify(_strip_imgs(_drop_bad_imgs(html)))
            msg = await _client().send_rich_message(
                chat_id, InputRichMessage(html=stripped), **kwargs
            )
            _mark_bad_imgs(html)
        mid = int(msg.id)
        log.info("[rich sent] mid=%s chat=%s", mid, chat_id)
        set_anchor(chat_id, mid)
        return mid
    except AttributeError as e:
        # pyroblack bot bug: raw Updates parses fine over MTProto but its
        # utils.parse_messages expects .messages — the message IS sent, so
        # recover the id from the raw payload instead of re-sending (dupe).
        _mid = _mid_from_updates(e)
        if _mid:
            log.info("[rich sent/updates] mid=%s chat=%s", _mid, chat_id)
            set_anchor(chat_id, _mid)
            return _mid
        log.warning(
            "send_rich_message sent but raw id not recoverable (%s)",
            type(e).__name__,
        )
        return None
    except Exception:
        # Permission denials are steady chat state, not a bug: a full
        # traceback per card attempt just spams the log.
        from pyrogram.errors import ChatWriteForbidden, ChannelPrivate

        if isinstance(sys.exc_info()[1], (ChatWriteForbidden, ChannelPrivate)):
            log.info(
                "rich send skipped — no write access in %s (%s)",
                chat_id, type(sys.exc_info()[1]).__name__,
            )
            return None
        log.warning("send_rich_message failed", exc_info=True)
        return None
    finally:
        if temp_anchor is not None:
            # Fire-and-forget: the card is already out, the anchor has done
            # its job. A stuck delete must never block the caller's reply
            # edit (this froze /ping in groups — delete_msg caps the RPC
            # and runs in the background here).
            asyncio.get_running_loop().create_task(
                delete_msg(chat_id, temp_anchor.id)
            )


async def edit_rich(chat_id: int, message_id: int, html: str, reply_markup=None) -> bool:
    """Edit a rich message through the pyroblack client.

    Native MTProto edits keep the premium-emoji document entities intact —
    the HTTP Bot API strips them back to plain emoji in groups.
    """
    from pyrogram.errors import ChannelPrivate, ChatWriteForbidden, MessageIdInvalid, MessageNotModified
    from pyrogram.raw import functions as raw_functions
    from pyrogram.types import InputRichMessage

    if not message_id:
        # Nothing to edit (a failed send returned None) — say so instead of
        # letting EditMessage blow up on id=None.
        return False
    try:
        c = _client()
        if _mid_imgs_broken(chat_id, message_id):
            # This message already proved it rejects img edits — go straight
            # to the stripped body, no failed first attempt.
            html = _strip_imgs(html)
        html = _promote_plain(html)
        bhtml = _beautify(_drop_bad_imgs(html))
        log.info(
            "[rich edit] chat=%s mid=%s emoji_tags=%s reply_markup=%s",
            chat_id, message_id, bhtml.count("<tg-emoji"), bool(reply_markup),
        )
        if os.environ.get("RICH_DEBUG_DUMP", "").lower() in ("1", "true", "yes"):
            try:
                import time as _t

                with open(f"/tmp/rich_edit_{int(message_id)}_{int(_t.time())}.html", "w") as _f:
                    _f.write(bhtml)
            except Exception:  # noqa: BLE001
                pass
        try:
            rpc = raw_functions.messages.EditMessage(
                peer=await c.resolve_peer(chat_id),
                id=int(message_id),
                rich_message=InputRichMessage(html=bhtml).write(),
                reply_markup=await reply_markup.write(c) if reply_markup else None,
            )
            await asyncio.wait_for(c.invoke(rpc), 15)
            return True
        except MessageNotModified:
            return True
        except (MessageIdInvalid, ChatWriteForbidden, ChannelPrivate):
            return False
        except asyncio.TimeoutError:
            raise
        except Exception as e:
            if not _IMG_TAG_RE.search(bhtml):
                raise
            # A dead <img> rejects the whole edit: retry once without images.
            # Log the real rejection once — if Telegram rejects the img for a
            # non-image reason, this line is the only place that shows it.
            log.warning(
                "[rich edit] failed with <img> tags — retrying stripped "
                "(chat=%s mid=%s err=%s: %s urls=%s)",
                chat_id, message_id, type(e).__name__, str(e)[:200],
                _img_urls(bhtml),
            )
            _mark_mid_imgs_broken(chat_id, message_id)
            stripped = _beautify(_strip_imgs(_drop_bad_imgs(html)))
            rpc = raw_functions.messages.EditMessage(
                peer=await c.resolve_peer(chat_id),
                id=int(message_id),
                rich_message=InputRichMessage(html=stripped).write(),
                reply_markup=await reply_markup.write(c) if reply_markup else None,
            )
            await asyncio.wait_for(c.invoke(rpc), 15)
            _mark_bad_imgs(html)
            return True
    except MessageNotModified:
        return True
    except Exception:
        # MESSAGE_ID_INVALID means the message is gone (deleted by a user or
        # the chat's history was cleared) — no edit can ever succeed, so it
        # is not an error worth a traceback every queue update.
        from pyrogram.errors import ChatWriteForbidden, ChannelPrivate
        from pyrogram.errors.exceptions.bad_request_400 import MessageIdInvalid
        if isinstance(sys.exc_info()[1], MessageIdInvalid) or "MESSAGE_ID_INVALID" in \
                str(sys.exc_info()[1]):
            log.debug("rich edit skipped — message gone in %s (mid=%s)",
                      chat_id, message_id)
            return False
        # Lost write access mid-session is steady chat state — quiet skip.
        if isinstance(sys.exc_info()[1], (ChatWriteForbidden, ChannelPrivate)):
            log.info(
                "rich edit skipped — no write access in %s (%s)",
                chat_id, type(sys.exc_info()[1]).__name__,
            )
            return False
        log.warning("rich edit failed in %s", chat_id, exc_info=True)
        return False


async def send_rich_draft(chat_id: int, draft_id: int, html: str) -> bool:
    """Stream a partial rich message (30-second preview) while generating."""
    from pyrogram.types import InputRichMessage

    try:
        await _client().send_rich_message_draft(
            chat_id, int(draft_id), InputRichMessage(html=_beautify(html))
        )
        return True
    except Exception:
        log.debug("draft stream skipped", exc_info=True)
        return False


async def ai_stream(chat_id: int, chat_id_int: int, chunk_html: str) -> None:
    """Convenience wrapper the AI lane calls with progressive HTML."""
    await send_rich_draft(chat_id, chat_id_int, chunk_html)


async def edit_reply_markup(chat_id: int, message_id: int, reply_markup) -> bool:
    """Edit only the inline keyboard via the client (keeps emoji icons)."""
    from pyrogram.raw import functions as raw_functions

    try:
        c = _client()
        await c.invoke(
            raw_functions.messages.EditMessage(
                peer=await c.resolve_peer(chat_id),
                id=int(message_id),
                reply_markup=await reply_markup.write(c),
            )
        )
        return True
    except Exception:
        log.warning("reply-markup edit failed in %s", chat_id, exc_info=True)
        return False


async def delete_msg(chat_id: int, message_id: int) -> bool:
    forget_anchor(chat_id, message_id)
    try:
        # A stuck delete RPC (observed: channels.DeleteMessages losing its
        # response in supergroups) must never wedge its caller — cap it.
        await asyncio.wait_for(
            _client().delete_messages(chat_id, [int(message_id)]), 10
        )
        return True
    except Exception:
        log.warning("delete failed in %s for %s", chat_id, message_id, exc_info=True)
        return False


class RichMystic:
    """Drop-in status-message adapter for code that expects a pyrogram Message.

    edit_text/delete/reply_text map onto the MTProto rich-message helpers,
    so stream()/helpers can drive a rich card instead of a plain bubble.
    """

    def __init__(self, chat_id: int, message_id: int):
        self.chat_id = chat_id
        self.id = message_id

    async def edit_text(self, text: str, reply_markup=None, **kw) -> bool:
        if not self.id:
            return False
        return await edit_rich(self.chat_id, self.id, _style_status(text))

    async def edit(self, text: str, reply_markup=None, **kw) -> bool:
        return await self.edit_text(text)

    async def reply_text(self, text: str, reply_markup=None, **kw) -> "RichMystic":
        mid = await send_rich(self.chat_id, _style_status(text))
        return RichMystic(self.chat_id, mid) if mid else self

    async def delete(self, **kw) -> bool:
        if not self.id:
            return False
        return await delete_msg(self.chat_id, self.id)


def _style_status(text: str) -> str:
    """Turn a plain status/error string into a styled rich body.

    Every bot status flows through here (play errors, download progress,
    join failures …), so they all ship the same card look instead of a
    bare <p> bubble: leading emoji becomes a premium-emoji heading, the
    first line is the title, the rest sits in a callout block.
    """
    if not isinstance(text, str):
        text = str(text)
    if re.search(r"<(?:h[1-6]|p|table|blockquote|aside|pre|footer|details|tg-button-row)\b", text):
        # already richly built by the caller — leave it alone
        return text
    esc = rich_esc(text)
    lead_html = ""
    em = re.match(r"\s*(<tg-emoji\b[^>]*>.*?</tg-emoji>)", esc, re.S)
    if em:
        lead_html = em.group(1)
        esc = esc[em.end():].lstrip()
    first, _, rest = esc.partition("\n")
    first = first.strip()
    lead = ""
    if not lead_html and first and first[0].isprintable() and not first[0].isalnum() \
            and not first[0].isspace() and first[0] not in "&<*-–—([{~`\"'’“_#!?.,:;/|":
        lead = first[0]
        body = first[1:].lstrip("\ufe0f\u200d\u20e3 \t")
    else:
        body = first
    visible = len(re.sub(r"<[^>]+>", "", body))
    if not body:
        return lead_html or ""
    if visible > 64:
        full = f"{lead_html} {esc.strip()}".strip().replace("\n", "<br>")
        return (
            "<table bordered striped compact>"
            f"<tr><td>{pemoji('💠')} <b>Status</b></td>"
            f"<td>{full}</td></tr></table>"
        )
    icon = lead_html or pemoji(lead or "💠")
    heading = f"<h4>{icon} {body}</h4>"
    rest = rest.strip()
    if rest:
        if "\n" not in rest and len(re.sub(r"<[^>]+>", "", rest)) <= 90:
            return heading + rich_note(rest)
        return (
            heading
            + "<table bordered striped compact>"
            f"<tr><td>{pemoji('📝')} <b>Details</b></td>"
            f"<td>{rest.replace(chr(10), '<br>')}</td></tr></table>"
        )
    return heading


_PROMOTE_P_RE = re.compile(
    r"\s*<p\b[^>]*>(.*?)</p>\s*((?:<tg-button-row\b.*)?)", re.S | re.I
)
_PROMOTE_BLOCK_RE = re.compile(
    r"<(?:h[1-6]|p|table|blockquote|aside|pre|footer|details)\b", re.I
)


def _promote_plain(html: str) -> str:
    """Upgrade a bare <p> card into a premium status layout.

    Many old command paths still send ``<p>text</p>`` (optionally followed by
    a rich button row). Route those through _style_status so they get a
    heading plus a table/quote instead of a bare paragraph.
    """
    if not isinstance(html, str):
        return html
    m = _PROMOTE_P_RE.fullmatch(html)
    if not m:
        return html
    inner, tail = m.groups()
    if _PROMOTE_BLOCK_RE.search(inner):
        return html
    return _style_status(inner) + (tail or "")


def no_preview() -> LinkPreviewOptions:
    return LinkPreviewOptions(is_disabled=True)


def downloading_html() -> str:
    """Premium card shown while the next playlist track is being fetched."""
    body = rich_heading(
        f"{pemoji('📥')} ᴅᴏᴡɴʟᴏᴀᴅɪɴɢ ɴᴇxᴛ ᴛʀᴀᴄᴋ", level=4
    )
    body += (
        "<table bordered striped compact>"
        f"<tr><td>{pemoji('🎶')} <b>ꜱᴏᴜʀᴄᴇ</b></td>"
        "<td>ᴘʟᴀʏʟɪꜱᴛ</td></tr>"
        f"<tr><td>{pemoji('📦')} <b>ꜱᴛᴀᴛᴜꜱ</b></td>"
        "<td>ᴅᴏᴡɴʟᴏᴀᴅɪɴɢ</td></tr>"
        "</table>"
    )
    body += rich_note(
        f"{pemoji('✨')} Fetching the next track from your playlist. "
        "This may take a moment."
    )
    return body


def status_html(text: str) -> str:
    """Public helper for callers that need a styled status body to edit."""
    return _style_status(text)


async def status_card(chat_id: int, text: str, fallback_message=None,
                      note: str | None = None):
    """Send a rich 'working on it...' card and return its adapter handle.

    fallback_message: a pyrogram Message used verbatim (reply) when the rich
    send fails, so the status stays visible instead of silently no-oping.
    note: optional one-line hint added below the status heading.
    """
    if fallback_message is not None:
        set_anchor(chat_id, fallback_message.id)
    body = _style_status(text)
    if note:
        body += rich_note(rich_esc(note))
    mid = await send_rich(chat_id, body, reply_to=get_anchor(chat_id))
    if not mid and fallback_message is not None:
        try:
            return await fallback_message.reply_text(
                text, link_preview_options=no_preview()
            )
        except Exception:  # noqa: BLE001
            return RichMystic(chat_id, None)
    return RichMystic(chat_id, mid)


def ids_of(m) -> tuple[int | None, int | None]:
    """(chat_id, message_id) for a RichMystic or a pyrogram Message."""
    chat_id = getattr(m, "chat_id", None)
    if chat_id is None:
        chat_id = getattr(getattr(m, "chat", None), "id", None)
    return chat_id, getattr(m, "id", None)


async def send_note(chat_id: int, text: str, heading: str | None = None,
                    style: str = "primary") -> int | None:
    """One-off rich notice card (admin actions, statuses, log lines).

    Show the note above a centered close row.
    """
    body = ""
    if heading:
        body += rich_heading(f"{pemoji('🎵')} {rich_esc(heading)}", level=4)
    body += rich_note(rich_esc(text))
    body += rich_button_row(
        rich_button(f"{pemoji('❌')} ᴄʟᴏsᴇ", callback_data="close", style="danger",
                    ),
        align="center",
    )
    return await send_rich(chat_id, body)


async def edit_any(mystic, text: str, reply_markup=None) -> bool:
    """Rich-edit a message; pyrogram edit_text is the failure fallback.

    Accepts a RichMystic or a pyrogram Message so every edit site can stay
    row-blind: first try the rich edit, then the classic edit.
    """
    chat_id, mid = ids_of(mystic)
    if chat_id and mid:
        try:
            if await edit_rich(chat_id, mid, _style_status(text)):
                return True
        except Exception:  # noqa: BLE001
            pass
    try:
        await mystic.edit_text(text, reply_markup=reply_markup,
                               link_preview_options=no_preview())
        return True
    except Exception:  # noqa: BLE001
        return False


async def reply_note(message, text: str, **kw) -> int | None:
    """Reply to a command with a rich notice card; plain reply is the fallback."""
    try:
        mid = await send_rich(message.chat.id, _style_status(text))
    except Exception:
        mid = None
    if mid:
        return mid
    try:
        reply = await message.reply_text(text, **kw)
        return reply.id
    except Exception:
        return None



async def reply_rich(message, text: str, reply_markup=None) -> int | None:
    """Reply with a rich card; returns the new message id (or None)."""
    try:
        return await send_rich(message.chat.id, _style_status(text),
                               reply_markup=reply_markup)
    except Exception:  # noqa: BLE001
        return None


