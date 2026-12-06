# All rights reserved.
#
# YukkiMusic-style action / stats cards rendered as Venom rich messages.
# Every emoji used here comes from VenomX/utils/smart_emoji_db.json (via
# pemoji) so the cards never fall back to a plain system emoji.
#

import html as _html

from VenomX.utils.formatters import seconds_to_min
from VenomX.utils.rich_msg import (
    no_preview,
    pemoji,
    reply_note,
    rich_button,
    rich_button_row,
    rich_esc,
    rich_heading,
    rich_url_button,
    send_rich,
)


def _t(_, key: str, default: str) -> str:
    try:
        return _[key]
    except Exception:  # noqa: BLE001
        return default


def _row(emoji: str, label: str, value: str) -> str:
    return (
        f"<tr><td>{pemoji(emoji)} {rich_esc(label)}</td>"
        f"<td>{value}</td></tr>"
    )


def _table(rows) -> str:
    return (
        "<table bordered striped compact>\n"
        + "".join(rows)
        + "</table>"
    )


def _link(url, title) -> str:
    title = rich_esc(title or "ᴜɴᴋɴᴏᴡɴ")
    if url:
        return f'<a href="{_html.escape(str(url), quote=True)}">{title}</a>'
    return f"<b>{title}</b>"


def track_url(entry) -> str | None:
    try:
        url = entry.get("url")
        if url:
            return url
        vid = str(entry.get("vidid") or "")
        if (
            vid
            and vid not in ("telegram", "soundcloud")
            and "index_" not in vid
            and "live_" not in vid
        ):
            return f"https://youtu.be/{vid}"
    except Exception:  # noqa: BLE001
        pass
    return None


def playing_entry(chat_id):
    try:
        from VenomX.misc import db

        got = db.get(chat_id)
        if got:
            return got[0]
    except Exception:  # noqa: BLE001
        pass
    return {}


def _position(entry) -> str:
    try:
        played = int(entry.get("played") or 0)
    except Exception:  # noqa: BLE001
        played = 0
    dur = entry.get("dur") or "--:--"
    return f"{rich_esc(seconds_to_min(played))} / {rich_esc(dur)}"


def _who(user) -> str:
    if isinstance(user, str):
        return rich_esc(user)
    if user is None:
        return "ᴜɴᴋɴᴏᴡɴ"
    try:
        from VenomX.utils.rich_msg import rich_user_link

        return rich_user_link(user)
    except Exception:  # noqa: BLE001
        return rich_esc(getattr(user, "mention", "ᴜɴᴋɴᴏᴡɴ"))


def _track_rows(_, entry) -> list:
    return [
        _row("🎵", _t(_, "card_track", "Track"),
             _link(track_url(entry), entry.get("title"))),
        _row("⏱", _t(_, "card_position", "Position"), _position(entry)),
    ]


def _btn(emoji: str, label: str, callback: str, style: str) -> str:
    return rich_button(
        f"{pemoji(emoji)} {rich_esc(label)}",
        callback_data=callback,
        style=style,
    )


_CLOSE = ("❌", "CLOSE_BUTTON", "close", "danger")


def _btn_row(_, chat_id, action: str) -> str:
    emoji, key, callback, style, default = {
        "pause": ("⏸", "card_btn_pause", f"ADMIN Pause|{chat_id}", "danger", "Pause"),
        "resume": ("▶", "card_btn_resume", f"ADMIN Resume|{chat_id}", "success", "Resume"),
        "mute": ("🔇", "card_btn_mute", f"ADMIN Mute|{chat_id}", "primary", "Mute"),
        "unmute": ("🔊", "card_btn_unmute", f"ADMIN Unmute|{chat_id}", "success", "Unmute"),
    }[action]
    close = _btn(_CLOSE[0], _t(_, _CLOSE[1], "Close"), _CLOSE[2], _CLOSE[3])
    toggle = _btn(emoji, _t(_, key, default), callback, style)
    return rich_button_row(toggle, close, align="center")


def _close_row(_) -> str:
    return rich_button_row(
        _btn(_CLOSE[0], _t(_, _CLOSE[1], "Close"), _CLOSE[2], _CLOSE[3]),
        align="center",
    )


def _card(_, heading_emoji: str, heading: str, rows, chat_id, action=None) -> str:
    body = rich_heading(
        f"{pemoji(heading_emoji)} {rich_esc(heading)}", level=4
    )
    body += _table(rows)
    if action:
        body += _btn_row(_, chat_id, action)
    else:
        body += _close_row(_)
    return body


def pause_card(_, chat_id, entry=None, user=None) -> str:
    entry = entry or playing_entry(chat_id)
    rows = _track_rows(_, entry)
    rows.append(_row("👤", _t(_, "card_paused_by", "Paused by"),
                     _who(user)))
    return _card(_, "⏸", _t(_, "card_paused_title", "Paused playback"),
                 rows, chat_id, "resume")


def resume_card(_, chat_id, entry=None, user=None) -> str:
    entry = entry or playing_entry(chat_id)
    rows = _track_rows(_, entry)
    rows.append(_row("👤", _t(_, "card_resumed_by", "Resumed by"),
                     _who(user)))
    return _card(_, "▶", _t(_, "card_resumed_title", "Resumed playback"),
                 rows, chat_id, "pause")


def already_paused_card(_, chat_id, entry=None) -> str:
    entry = entry or playing_entry(chat_id)
    rows = _track_rows(_, entry)
    rows.append(_row("⚠", _t(_, "card_status", "Status"),
                     rich_esc(_t(_, "card_already_paused", "Music is already paused."))))
    return _card(_, "⏸", _t(_, "card_already_paused_title", "Already Paused"),
                 rows, chat_id, "resume")


def already_resumed_card(_, chat_id, entry=None) -> str:
    entry = entry or playing_entry(chat_id)
    rows = _track_rows(_, entry)
    rows.append(_row("⚠", _t(_, "card_status", "Status"),
                     rich_esc(_t(_, "card_already_playing", "Music is already playing."))))
    return _card(_, "▶", _t(_, "card_already_playing_title", "Already Playing"),
                 rows, chat_id, "pause")


def mute_card(_, chat_id, entry=None, user=None) -> str:
    entry = entry or playing_entry(chat_id)
    rows = _track_rows(_, entry)
    rows.append(_row("👤", _t(_, "card_muted_by", "Muted by"),
                     _who(user)))
    return _card(_, "🔇", _t(_, "card_muted_title", "Muted playback"),
                 rows, chat_id, "unmute")


def unmute_card(_, chat_id, entry=None, user=None) -> str:
    entry = entry or playing_entry(chat_id)
    rows = _track_rows(_, entry)
    rows.append(_row("👤", _t(_, "card_unmuted_by", "Unmuted by"),
                     _who(user)))
    return _card(_, "🔊", _t(_, "card_unmuted_title", "Unmuted playback"),
                 rows, chat_id, "mute")


def already_muted_card(_, chat_id, entry=None) -> str:
    entry = entry or playing_entry(chat_id)
    rows = _track_rows(_, entry)
    rows.append(_row("⚠", _t(_, "card_status", "Status"),
                     rich_esc(_t(_, "card_already_muted", "Music is already muted."))))
    return _card(_, "🔇", _t(_, "card_already_muted_title", "Already Muted"),
                 rows, chat_id, "unmute")


def already_unmuted_card(_, chat_id, entry=None) -> str:
    entry = entry or playing_entry(chat_id)
    rows = _track_rows(_, entry)
    rows.append(_row("⚠", _t(_, "card_status", "Status"),
                     rich_esc(_t(_, "card_already_unmuted", "Music is not muted."))))
    return _card(_, "🔊", _t(_, "card_already_unmuted_title", "Already Unmuted"),
                 rows, chat_id, "mute")


def loop_card(_, chat_id, user=None, count=0, entry=None) -> str:
    entry = entry if entry is not None else playing_entry(chat_id)
    rows = _track_rows(_, entry)
    rows.append(_row("🔁", _t(_, "card_loop_count", "Loop Count"),
                     f"<code>{rich_esc(count)}×</code>"))
    rows.append(_row("👤", _t(_, "card_loop_by", "Enabled by"), _who(user)))
    return _card(_, "🔁", _t(_, "card_loop_enabled_title", "Loop Enabled"),
                 rows, chat_id)


def loop_disabled_card(_, chat_id, user=None, entry=None) -> str:
    entry = entry if entry is not None else playing_entry(chat_id)
    rows = _track_rows(_, entry)
    rows.append(_row("👤", _t(_, "card_loop_off_by", "Disabled by"), _who(user)))
    return _card(_, "🔁", _t(_, "card_loop_disabled_title", "Loop Disabled"),
                 rows, chat_id)


def seek_card(_, chat_id, user=None, position=None, entry=None) -> str:
    entry = entry if entry is not None else playing_entry(chat_id)
    rows = _track_rows(_, entry)
    if position:
        rows.append(_row("⏩", _t(_, "card_seek_to", "Seeked To"),
                         rich_esc(position)))
    rows.append(_row("👤", _t(_, "card_requested_by", "Requested by"), _who(user)))
    return _card(_, "⏩", _t(_, "card_seek_title", "Seeked"), rows, chat_id)


def shuffle_card(_, chat_id, user=None, count=0) -> str:
    rows = [
        _row("🗂", _t(_, "card_queue_count", "Tracks in Queue"),
             f"<code>{rich_esc(count)}</code>"),
        _row("👤", _t(_, "card_requested_by", "Requested by"), _who(user)),
    ]
    return _card(_, "🔀", _t(_, "card_shuffle_title", "Queue Shuffled"),
                 rows, chat_id)


def queue_ended_card(_, chat_id, user=None, entry=None) -> str:
    entry = entry if entry is not None else playing_entry(chat_id)
    rows = _track_rows(_, entry)
    rows.append(_row("👤", _t(_, "card_stopped_by", "Stopped by"), _who(user)))
    rows.append(
        _row(
            "🗂",
            _t(_, "card_status", "Status"),
            rich_esc(_t(_, "card_queue_ended",
                        "No more tracks were queued, so playback has stopped.")),
        )
    )
    return _card(_, "⏹", _t(_, "card_queue_ended_title", "Queue Ended"),
                 rows, chat_id)


def stopped_card(_, chat_id, user=None, entry=None) -> str:
    entry = entry or playing_entry(chat_id)
    rows = _track_rows(_, entry)
    rows.append(_row("👤", _t(_, "card_stopped_by", "Stopped by"),
                     _who(user)))
    body = rich_heading(
        f"{pemoji('⏹')} {rich_esc(_t(_, 'card_stopped_title', 'Playback stopped'))}",
        level=4,
    )
    body += _table(rows)
    return body


def startup_card(
    *,
    bot_id,
    name,
    username=None,
    owner=None,
    platform="Linux",
    python_version="3.12",
    tgcalls_version="unknown",
    support_url=None,
    channel_url=None,
) -> str:
    """Startup banner sent to LOGGER_ID as a rich card."""
    display = rich_esc(name or "VenomMusic")
    if username:
        display = (
            f'<a href="https://t.me/{_html.escape(str(username), quote=True)}">'
            f"{display}</a>"
        )
    body = rich_heading(f"{pemoji('🎵')} {display}", level=3)
    body += (
        f"<aside>{pemoji('✨')} "
        "<i>Bot started successfully and is ready to play music.</i></aside>"
    )
    rows = [
        _row("🪪", "Bot ID", f"<code>{rich_esc(bot_id)}</code>"),
        _row("👤", "Name", display),
        _row(
            "🔗", "Username",
            f"@{rich_esc(username)}" if username else "—",
        ),
        _row("👑", "Owner", f"<code>{rich_esc(owner)}</code>"),
        _row("🌐", "Platform", rich_esc(platform)),
        _row("🐍", "Python", f"v{rich_esc(python_version)}"),
        _row("⚙", "PyTgCalls", f"v{rich_esc(tgcalls_version)}"),
    ]
    body += _table(rows)
    body += (
        "<blockquote>"
        f"{pemoji('🚀')} <b>Ready to play music</b><br>"
        f"{pemoji('💎')} <b>Premium UI active</b><br>"
        f"{pemoji('🔥')} <b>Voicechat connected</b>"
        "</blockquote>"
    )
    if username:
        body += rich_button_row(
            rich_url_button(
                f"{pemoji('➕')} ᴀᴅᴅ ᴛᴏ ɢʀᴏᴜᴘ",
                f"https://t.me/{username}?startgroup=true",
                style="success",
            ),
            align="center",
        )
    links = []
    if support_url:
        links.append(
            rich_url_button(f"{pemoji('🆘')} ꜱᴜᴘᴘᴏʀᴛ", support_url, style="primary")
        )
    if channel_url:
        links.append(
            rich_url_button(f"{pemoji('📣')} ᴄʜᴀɴɴᴇʟ", channel_url, style="danger")
        )
    if links:
        body += rich_button_row(*links, align="center")
    return body


def stats_section(emoji: str, title: str, rows, *, expanded=False) -> str:
    body = (
        f"<details{' open' if expanded else ''}>\n"
        f"<summary>{pemoji(emoji)} <b>{rich_esc(title)}</b></summary>\n"
        + _table(rows)
        + "\n</details>\n"
    )
    return body


def stats_row(emoji: str, label: str, value) -> str:
    return _row(emoji, label, value)


async def send_card(message, html: str, fallback: str | None = None):
    """Reply with a rich card; fall back to a plain reply on failure."""
    try:
        mid = await send_rich(message.chat.id, html)
    except Exception:  # noqa: BLE001
        mid = None
    if not mid and fallback:
        try:
            await reply_note(
                message, fallback, link_preview_options=no_preview()
            )
        except Exception:  # noqa: BLE001
            pass
    return mid


async def send_card_chat(chat_id, html: str):
    """Send a rich card to a chat (callback panel path)."""
    try:
        return await send_rich(chat_id, html)
    except Exception:  # noqa: BLE001
        return None
