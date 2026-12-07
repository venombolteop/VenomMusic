
# All rights reserved.
#
# Stats module — rich-message cards (Bot API 10.3) + Venom branding.
#

import asyncio
import platform
from sys import version as pyver

import psutil
from pyrogram import __version__ as pyrover
from pyrogram import filters
from pyrogram.types import CallbackQuery
from pymongo.errors import PyMongoError
from pytgcalls.__version__ import __version__ as pytgver

import config
from config import BANNED_USERS
from strings import command
from VenomX import Platform, app
from VenomX.core.userbot import assistants
from VenomX.core.mongo import mongodb
from VenomX.misc import SUDOERS
from VenomX.plugins import ALL_MODULES
from VenomX.utils.database import (
    get_global_tops,
    get_particulars,
    get_queries,
    served_chat_count,
    served_user_count,
    get_sudoers,
    get_top_chats,
    get_topp_users,
)
from VenomX.utils.decorators.language import language, languageCB
from VenomX.utils.formatters import platform_name
from VenomX.utils.inline.stats import (
    back_stats_buttons,
    back_stats_markup,
    get_stats_markup,
    overallback_stats_markup,
    stats_buttons,
    top_ten_stats_markup,
)
from VenomX.utils.rich_cards import stats_row, stats_section
from VenomX.utils.rich_msg import (
    no_preview,
    edit_rich,
    pemoji,
    rich_esc,
    rich_heading,
    rich_img,
    rich_note,
    send_rich,
)

loop = asyncio.get_running_loop()


def _disk_label() -> str:
    try:
        disk = psutil.disk_usage("/")
        used = disk.used / (1024.0 ** 3)
        total = disk.total / (1024.0 ** 3)
        return f"{used:.1f} / {total:.1f} GiB"
    except Exception:  # noqa: BLE001
        return "—"


def _ram_label() -> str:
    try:
        vm = psutil.virtual_memory()
        used = vm.used / (1024.0 ** 3)
        total = vm.total / (1024.0 ** 3)
        return f"{used:.1f} / {total:.1f} GiB"
    except Exception:  # noqa: BLE001
        return "—"


def _cpu_label() -> str:
    try:
        freq = psutil.cpu_freq().current
        return f"{freq / 1000:.2f} GHz" if freq >= 1000 else f"{freq:.0f} MHz"
    except Exception:  # noqa: BLE001
        return "—"


def _v(value) -> str:
    return f"<code>{rich_esc(str(value))}</code>"


async def _zone_card(_, markup: str, image_url: str) -> str:
    """Shared 'full stats zone' card: live glance + help text + buttons."""
    served_chats = await served_chat_count()
    served_users = await served_user_count()
    total_queries = await get_queries()
    body = rich_img(image_url)
    body += rich_heading(f'{pemoji("📊")} ꜰᴜʟʟ ꜱᴛᴀᴛꜱ ᴢᴏɴᴇ', level=3)
    body += f"<aside><i>{pemoji('✨')} {rich_esc(_['stats_zone_tagline'])}</i></aside>"
    body += rich_note(f"{pemoji('🟢')} <b>{rich_esc(_['stats_online'])}</b>")
    body += stats_section(
        "📌",
        _["stats_quick_glance"],
        [
            stats_row("🧩", _["stats_modules"], _v(len(ALL_MODULES))),
            stats_row("🛸", _["stats_chats"], _v(served_chats)),
            stats_row("👤", _["stats_users"], _v(served_users)),
            stats_row("❤", _["stats_queries"], _v(total_queries)),
        ],
        expanded=True,
    )
    body += rich_note(rich_esc(_["stats_zone_intro"]))
    body += rich_note(rich_esc(_["stats_zone_hint"]))
    body += markup
    return body


@app.on_message(command("STATS_COMMAND") & ~BANNED_USERS)
@language
async def stats_global(client, message, _):
    is_sudo = getattr(message.from_user, "id", None) in SUDOERS
    body = await _zone_card(_, stats_buttons(_, is_sudo), config.STATS_IMG_URL)
    mid = await send_rich(message.chat.id, body)
    if not mid:
        # Rich card failed (dead header image, API hiccup) — answer plainly
        # instead of silence.
        try:
            await message.reply_text(
                f"@{app.username}\n{_['stats_zone_tagline']}\n{_['stats_zone_hint']}",
                link_preview_options=no_preview(),
            )
        except Exception:
            pass


@app.on_message(command("GSTATS_COMMAND") & ~BANNED_USERS)
@language
async def gstats_global(client, message, _):
    mystic = await send_rich(
        message.chat.id, rich_note(rich_esc(_["gstats_1"]))
    )
    if not mystic:
        # Status card failed — answer now so the command is never silent.
        try:
            await message.reply_text(
                _["gstats_1"], link_preview_options=no_preview()
            )
        except Exception:
            pass

    async def _finish(body: str, fallback_text: str):
        """Edit the status card when it exists; else send/fallback an answer."""
        if mystic:
            ok = await edit_rich(message.chat.id, mystic, body)
            if ok:
                return
        if not await send_rich(message.chat.id, body):
            try:
                await message.reply_text(
                    fallback_text, link_preview_options=no_preview()
                )
            except Exception:
                pass

    stats = await get_global_tops()
    if not stats:
        await asyncio.sleep(1)
        return await _finish(rich_note(rich_esc(_["gstats_2"])), _["gstats_2"])

    def get_stats():
        results = {}
        for i in stats:
            top_list = stats[i]["spot"]
            results[str(i)] = top_list
            list_arranged = dict(
                sorted(
                    results.items(),
                    key=lambda item: item[1],
                    reverse=True,
                )
            )
        if not results:
            return None
        videoid = None
        co = None
        for vidid, count in list_arranged.items():
            if vidid == "telegram":
                continue
            else:
                videoid = vidid
                co = count
            break
        return videoid, co

    try:
        videoid, co = await loop.run_in_executor(None, get_stats)
    except Exception as e:
        print(e)
        return
    if videoid is None:
        return await _finish(rich_note(rich_esc(_["gstats_2"])), _["gstats_2"])
    try:
        (
            title,
            duration_min,
            duration_sec,
            thumbnail,
            vidid,
        ) = await Platform.youtube.details(videoid, True)
    except Exception:
        # A dead lookup must not leave the command unanswered.
        title, thumbnail = None, None
    if title is None:
        return await _finish(rich_note(rich_esc(_["gstats_2"])), _["gstats_2"])
    title = title.title()
    upl = get_stats_markup(_, True if getattr(message.from_user, "id", None) in SUDOERS else False)
    # rich_img drops missing/non-http thumbs to "" — the card then renders
    # without the image instead of failing as a whole.
    body = rich_img(thumbnail)
    body += rich_heading(f'{pemoji("🏆")} ᴛᴏᴘ ᴘʟᴀʏᴇᴅ ᴛʀᴀᴄᴋ', level=4)
    body += (
        "<table bordered striped compact>"
        f"<tr><td>{pemoji('🎵')} <b>ᴛʀᴀᴄᴋ</b></td>"
        f"<td><b>{rich_esc(title)}</b></td></tr>"
        f"<tr><td>{pemoji('🔥')} <b>ᴘʟᴀʏꜱ</b></td>"
        f"<td><b>{rich_esc(co)}x</b> · {rich_esc(app.mention)}</td></tr>"
        "</table>"
    )
    body += upl
    await _finish(
        body,
        f"🏆 ᴛᴏᴘ ᴘʟᴀʏᴇᴅ ᴛʀᴀᴄᴋ\n{title} — {co}x",
    )


@app.on_callback_query(filters.regex("GetStatsNow") & ~BANNED_USERS)
@languageCB
async def top_users_ten(client, CallbackQuery: CallbackQuery, _):
    chat_id = CallbackQuery.message.chat.id
    callback_data = CallbackQuery.data.strip()
    what = callback_data.split(None, 1)[1]
    upl = back_stats_markup(_)
    try:
        await CallbackQuery.answer()
    except Exception:
        pass
    chat_id_cb = CallbackQuery.message.chat.id
    mid = CallbackQuery.message.id
    sub = f"ᴏғ {rich_esc(CallbackQuery.message.chat.title)}" if what == "Here" else what
    await edit_rich(
        chat_id_cb,
        mid,
        rich_heading(f'{pemoji("⏳")} ᴄᴏʟʟᴇᴄᴛɪɴɢ {sub}...', level=4),
    )
    if what == "Tracks":
        stats = await get_global_tops()
    elif what == "Chats":
        stats = await get_top_chats()
    elif what == "Users":
        stats = await get_topp_users()
    elif what == "Here":
        stats = await get_particulars(chat_id)
    if not stats:
        await asyncio.sleep(1)
        return await edit_rich(
            chat_id_cb, mid, rich_note(rich_esc(_["gstats_2"])) + upl
        )
    queries = await get_queries()

    def get_stats():
        results = {}
        for i in stats:
            top_list = stats[i] if what in ["Chats", "Users"] else stats[i]["spot"]
            results[str(i)] = top_list
            list_arranged = dict(
                sorted(
                    results.items(),
                    key=lambda item: item[1],
                    reverse=True,
                )
            )
        if not results:
            return None
        msg = ""
        limit = 0
        total_count = 0
        if what in ["Tracks", "Here"]:
            for items, count in list_arranged.items():
                total_count += count
                if limit == 10:
                    continue
                limit += 1
                details = stats.get(items)
                title = (details["title"][:35]).title()
                if items == "telegram":
                    msg += f"📁 ᴛᴇʟᴇɢʀᴀᴍ ꜰɪʟᴇꜱ  {count}x \n"
                else:
                    msg += f" {rich_esc(title)}  {count}x \n"
            temp = (
                _["gstats_4"].format(
                    queries,
                    app.mention,
                    len(stats),
                    total_count,
                    limit,
                )
                if what == "Tracks"
                else _["gstats_7"].format(len(stats), total_count, limit)
            )
            msg = temp + msg
        return msg, list_arranged

    try:
        got = await loop.run_in_executor(None, get_stats)
    except Exception as e:
        print(e)
        return
    if got is None:
        return await edit_rich(
            chat_id_cb, mid, rich_note(rich_esc(_["gstats_2"])) + upl
        )
    msg, list_arranged = got
    limit = 0
    if what in ["Users", "Chats"]:
        for items, count in list_arranged.items():
            if limit == 10:
                break
            try:
                extract = (
                    (await app.get_users(items)).first_name
                    if what == "Users"
                    else (await app.get_chat(items)).title
                )
                if extract is None:
                    continue
                await asyncio.sleep(0.5)
            except Exception:
                continue
            limit += 1
            msg += f" {rich_esc(extract)}  {count}x \n"
        temp = (
            _["gstats_5"].format(limit, app.mention)
            if what == "Chats"
            else _["gstats_6"].format(limit, app.mention)
        )
        msg = temp + msg
    body = rich_img(config.GLOBAL_IMG_URL)
    body += rich_heading(f'{pemoji("📊")} ᴠᴇɴᴏᴍ ᴛᴏᴘ ʟɪsᴛ', level=4)
    body += f"<p>{msg}</p>"
    body += upl
    await edit_rich(chat_id_cb, mid, body)


@app.on_callback_query(filters.regex("TopOverall") & ~BANNED_USERS)
@languageCB
async def overall_stats(client, CallbackQuery, _):
    callback_data = CallbackQuery.data.strip()
    what = callback_data.split(None, 1)[1]
    if what != "s":
        upl = overallback_stats_markup(_)
    else:
        upl = back_stats_buttons(_)
    try:
        await CallbackQuery.answer()
    except Exception:
        pass
    served_chats = await served_chat_count()
    served_users = await served_user_count()
    total_queries = await get_queries()
    blocked = len(BANNED_USERS)
    sudoers = len(SUDOERS)
    mod = len(ALL_MODULES)
    assistant = len(assistants)
    playlist_limit = config.SERVER_PLAYLIST_LIMIT
    fetch_playlist = config.PLAYLIST_FETCH_LIMIT
    song = config.SONG_DOWNLOAD_DURATION
    play_duration = config.DURATION_LIMIT_MIN
    if config.AUTO_LEAVING_ASSISTANT == str(True):
        ass = "Yes"
    else:
        ass = "No"
    body = rich_heading(f'{pemoji("📊")} ᴠᴇɴᴏᴍ ʙᴏᴛ sᴛᴀᴛs', level=3)
    body += f"<aside><i>{pemoji('✨')} {rich_esc(_['stats_live_note'])}</i></aside>"
    body += rich_note(f"{pemoji('🟢')} <b>{rich_esc(_['stats_online'])}</b>")
    body += stats_section(
        "👥",
        _["stats_bot_overview"],
        [
            stats_row("🧩", _["stats_modules"], _v(mod)),
            stats_row("🛸", _["stats_chats"], _v(served_chats)),
            stats_row("👤", _["stats_users"], _v(served_users)),
            stats_row("🚫", _["stats_blocked"], _v(blocked)),
            stats_row("👑", _["stats_sudoers"], _v(sudoers)),
            stats_row("❤", _["stats_queries"], _v(total_queries)),
            stats_row("💌", _["stats_assistants"], _v(assistant)),
        ],
    )
    body += stats_section(
        "⚙",
        _["stats_system"],
        [
            stats_row("🚀", _["stats_auto_leave"], rich_esc(ass)),
            stats_row(
                "⏱", _["stats_play_limit"],
                _v(f"{play_duration} {_['stats_minutes']}"),
            ),
            stats_row(
                "💠", _["stats_clean_limit"],
                _v(f"{song} {_['stats_minutes']}"),
            ),
            stats_row(
                "📖", _["stats_playlist_limit"],
                _v(f"{playlist_limit} / {fetch_playlist}"),
            ),
        ],
    )
    body += upl
    await edit_rich(CallbackQuery.message.chat.id, CallbackQuery.message.id, body)


@app.on_callback_query(filters.regex("bot_stats_sudo"))
@languageCB
async def sudo_stats(client, CallbackQuery, _):
    if CallbackQuery.from_user.id not in SUDOERS:
        return await CallbackQuery.answer("ᴏɴʟʏ ꜰᴏʀ ꜱᴜᴅᴏ ᴜꜱᴇʀ'ꜱ", show_alert=True)
    callback_data = CallbackQuery.data.strip()
    what = callback_data.split(None, 1)[1]
    if what != "s":
        upl = overallback_stats_markup(_)
    else:
        upl = back_stats_buttons(_)
    try:
        await CallbackQuery.answer()
    except Exception:
        pass
    os_name = platform_name()
    kernel = f"{platform.system()} {platform.release()}".strip()
    arch = platform.machine() or "—"
    p_core = psutil.cpu_count(logical=False)
    t_core = psutil.cpu_count(logical=True)
    ram = _ram_label()
    cpu_freq = _cpu_label()
    disk = _disk_label()
    mod = len(ALL_MODULES)
    try:
        db_stats = await mongodb.command("dbstats")
    except PyMongoError:
        db_stats = {}
    storage = db_stats.get("storageSize")
    storage_label = f"{storage / (1024 ** 2):.1f} MiB" if storage is not None else "—"

    served_chats = await served_chat_count()
    served_users = await served_user_count()
    total_queries = await get_queries()
    blocked = len(BANNED_USERS)
    sudoers = len(await get_sudoers())
    assistant = len(assistants)
    body = rich_heading(f'{pemoji("🖥")} ᴠᴇɴᴏᴍ ꜱᴜᴅᴏ ꜱᴛᴀᴛꜱ', level=3)
    body += f"<aside><i>{pemoji('✨')} {rich_esc(_['stats_live_note'])}</i></aside>"
    body += stats_section(
        "💻",
        _["stats_server"],
        [
            stats_row("🛡", _["stats_platform"], rich_esc(os_name)),
            stats_row("🧠", _["stats_kernel"], _v(kernel)),
            stats_row("🧬", _["stats_arch"], _v(arch)),
            stats_row("💾", _["stats_ram"], _v(ram)),
            stats_row("⚙", _["stats_cores"], _v(f"{p_core or '—'} / {t_core or '—'}")),
            stats_row("⏩", _["stats_cpu"], _v(cpu_freq)),
            stats_row("🌩", _["stats_disk"], _v(disk)),
        ],
        expanded=True,
    )
    body += stats_section(
        "🧩",
        _["stats_versions"],
        [
            stats_row("🐍", _["stats_python"], _v(pyver.split()[0])),
            stats_row("🚩", _["stats_pyrogram"], _v(pyrover)),
            stats_row("📞", _["stats_pytgcalls"], _v(pytgver)),
        ],
    )
    body += stats_section(
        "🌐",
        _["stats_mongo"],
        [
            stats_row("🗂", _["stats_db_storage"], _v(storage_label)),
            stats_row("📦", _["stats_db_collections"], _v(db_stats.get("collections", "—"))),
            stats_row("🔑", _["stats_db_objects"], _v(db_stats.get("objects", "—"))),
        ],
    )
    body += stats_section(
        "👥",
        _["stats_bot_overview"],
        [
            stats_row("🧩", _["stats_modules"], _v(mod)),
            stats_row("🛸", _["stats_chats"], _v(served_chats)),
            stats_row("👤", _["stats_users"], _v(served_users)),
            stats_row("❤", _["stats_queries"], _v(total_queries)),
            stats_row("🚫", _["stats_blocked"], _v(blocked)),
            stats_row("👑", _["stats_sudoers"], _v(sudoers)),
            stats_row("💌", _["stats_assistants"], _v(assistant)),
        ],
    )
    body += upl
    await edit_rich(CallbackQuery.message.chat.id, CallbackQuery.message.id, body)


@app.on_callback_query(
    filters.regex(pattern=r"^(TOPMARKUPGET|GETSTATS|GlobalStats)$") & ~BANNED_USERS
)
@languageCB
async def back_buttons(client, CallbackQuery, _):
    try:
        await CallbackQuery.answer()
    except Exception:
        pass
    command = CallbackQuery.matches[0].group(1)
    chat_id = CallbackQuery.message.chat.id
    mid = CallbackQuery.message.id
    if command == "TOPMARKUPGET":
        body = rich_img(config.GLOBAL_IMG_URL)
        body += rich_heading(f'{pemoji("📊")} ᴛᴏᴘ ꜱᴛᴀᴛꜱ ᴠɪᴇᴡ', level=3)
        body += f"<aside><i>{pemoji('✨')} {rich_esc(_['stats_zone_tagline'])}</i></aside>"
        body += rich_note(rich_esc(_["stats_top_hint"]))
        body += top_ten_stats_markup(_)
        await edit_rich(chat_id, mid, body)
    if command == "GlobalStats":
        body = await _zone_card(
            _,
            get_stats_markup(
                _,
                True if CallbackQuery.from_user.id in SUDOERS else False,
            ),
            config.GLOBAL_IMG_URL,
        )
        await edit_rich(chat_id, mid, body)
    if command == "GETSTATS":
        body = await _zone_card(
            _,
            stats_buttons(
                _,
                True if CallbackQuery.from_user.id in SUDOERS else False,
            ),
            config.STATS_IMG_URL,
        )
        await edit_rich(chat_id, mid, body)
