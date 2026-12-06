
# All rights reserved.
#
# Personal playlist module — rich-message panels (Bot API 10.3) + Venom branding.
#

from html import escape

from pyrogram import filters
from pyrogram.types import Message

from config import BANNED_USERS, SERVER_PLAYLIST_LIMIT
from strings import command
from VenomX import Platform, app
from VenomX.utils.database import (
    delete_playlist,
    get_playlist,
    get_playlist_names,
    save_playlist,
)
from VenomX.utils.decorators import language, languageCB
from VenomX.utils.decorators.play import botplaylist_markup
from VenomX.utils.inline.playlist import get_playlist_markup, warning_markup
from VenomX.utils.pastebin import Ayushbin
from VenomX.utils.rich_msg import (
    edit_rich,
    pemoji,
    rich_button,
    rich_button_row,
    rich_esc,
    rich_heading,
    rich_note_lines,
    rich_url_button,
    send_rich,
)
from VenomX.utils.stream.stream import stream
from VenomX.utils.rich_msg import reply_note, status_card


@app.on_message(command("PLAYLIST_COMMAND") & ~BANNED_USERS)
@language
async def check_playlist(client, message: Message, _):
    _playlist = await get_playlist_names(message.from_user.id)
    if _playlist:
        get = await status_card(message.chat.id, _["playlist_2"])
    else:
        return await reply_note(message, _["playlist_3"])
    tracks = []
    for name in _playlist:
        track = await get_playlist(message.from_user.id, name)
        if track:
            tracks.append((str(track["title"])[:70], str(track["duration"])))
    if not tracks:
        await get.delete()
        return await reply_note(message, _["playlist_3"])

    heading = rich_heading(f"{pemoji('🎵')} {rich_esc(_['playlist_4'].strip())}", level=4)
    link = None
    if len(tracks) > 8:
        listing = "\n\n".join(
            f"{i}. {title}\n{_['playlist_5'].format(duration)}"
            for i, (title, duration) in enumerate(tracks, 1)
        )
        try:
            link = await Ayushbin(listing)
        except Exception:
            pass
    for offset in range(0, len(tracks), 8):
        rows = []
        for i, (title, duration) in enumerate(tracks[offset:offset + 8], offset + 1):
            rows.append(f"<tr><td>{i}</td><td>{escape(title)}</td><td>{escape(duration)}</td></tr>")
        body = heading + "<table bordered striped compact>" + "".join(rows) + "</table>"
        if link:
            label = _["playlist_15"].partition("](")[0].lstrip("[")
            body += rich_button_row(rich_url_button(rich_esc(label), link))
        if not await send_rich(message.chat.id, body):
            await message.reply_text("\n".join(
                f"{i}. {title} · {duration}"
                for i, (title, duration) in enumerate(tracks[offset:offset + 8], offset + 1)
            ) + (f"\n{link}" if link else ""))
        if link:
            break
    await get.delete()


async def get_keyboard_html(_, user_id):
    _playlist = await get_playlist_names(user_id)
    count = len(_playlist)
    rows = []
    row = []
    for x in _playlist:
        _note = await get_playlist(user_id, x)
        title = _note["title"].title()
        row.append(
            rich_button(
                f"{pemoji('🗑')} {rich_esc(title)}",
                callback_data=f"del_playlist {x}",
                style="primary",
            )
        )
        if len(row) == 2:
            rows.append(rich_button_row(*row))
            row = []
    if row:
        rows.append(rich_button_row(*row))
    rows.append(
        rich_button_row(
            rich_button(
                f"{pemoji('🧨')} {_['PL_B_5']}",
                callback_data="delete_warning",
                style="danger",
            ),
            rich_button(
                f"{pemoji('❌')} {_['CLOSE_BUTTON']}",
                callback_data="close",
                style="primary",
            ),
        )
    )
    return "".join(rows), count


@app.on_message(command("DELETE_PLAYLIST_COMMAND") & filters.group & ~BANNED_USERS)
@language
async def del_group_message(client, message: Message, _):
    await send_rich(
        message.chat.id,
        rich_note_lines(_['playlist_6'])
        + rich_button_row(
            f'<tg-button type="url" style="primary" '
            f'url="https://t.me/{app.username}?start=delplaylists">'
            f'{pemoji("🔗")} ᴏᴘᴇɴ Dᴍ</tg-button>'
        ),
    )


@app.on_message(command("DELETE_PLAYLIST_COMMAND") & filters.private & ~BANNED_USERS)
@language
async def del_plist_msg(client, message: Message, _):
    _playlist = await get_playlist_names(message.from_user.id)
    if _playlist:
        body = rich_heading(f'{pemoji("🗑")} ᴅᴇʟᴇᴛᴇ ᴘʟᴀʏʟɪsᴛ', level=4)
        keyboard, count = await get_keyboard_html(_, message.from_user.id)
        body += rich_note_lines(_['playlist_7'].format(count))
        body += keyboard
        await send_rich(message.chat.id, body)
    else:
        return await reply_note(message, _["playlist_3"])


@app.on_callback_query(filters.regex("play_playlist") & ~BANNED_USERS)
@languageCB
async def play_playlist(client, CallbackQuery, _):
    callback_data = CallbackQuery.data.strip()
    mode = callback_data.split(None, 1)[1]
    user_id = CallbackQuery.from_user.id
    _playlist = await get_playlist_names(user_id)
    if not _playlist:
        try:
            return await CallbackQuery.answer(
                _["playlist_3"],
                show_alert=True,
            )
        except Exception:
            return
    chat_id = CallbackQuery.message.chat.id
    user_name = CallbackQuery.from_user.first_name
    await CallbackQuery.message.delete()
    result = []
    try:
        await CallbackQuery.answer()
    except Exception:
        pass
    video = True if mode == "v" else None
    from VenomX.utils.rich_msg import status_card

    mystic = await status_card(chat_id, _["play_1"])
    for vidids in _playlist:
        result.append(vidids)
    try:
        await stream(
            _,
            mystic,
            user_id,
            result,
            chat_id,
            user_name,
            CallbackQuery.message.chat.id,
            video,
            streamtype="playlist",
        )
    except Exception as e:
        ex_type = type(e).__name__
        err = e if ex_type == "AssistantErr" else _["general_3"].format(ex_type)
        return await mystic.edit_text(err)
    return await mystic.delete()


@app.on_message(command("PLAY_PLAYLIST_COMMAND") & ~BANNED_USERS & filters.group)
@languageCB
async def play_playlist_command(client, message, _):
    mode = message.command[0][0]
    user_id = message.from_user.id
    _playlist = await get_playlist_names(user_id)
    if not _playlist:
        try:
            return await message.reply(
                _["playlist_3"],
                quote=True,
            )
        except Exception:
            return

    chat_id = message.chat.id
    user_name = message.from_user.first_name

    try:
        await message.delete()
    except Exception:
        pass

    result = []
    video = True if mode == "v" else None
    from VenomX.utils.rich_msg import status_card

    mystic = await status_card(message.chat.id, _["play_1"])

    for vidids in _playlist:
        result.append(vidids)

    try:
        await stream(
            _,
            mystic,
            user_id,
            result,
            chat_id,
            user_name,
            message.chat.id,
            video,
            streamtype="playlist",
        )
    except Exception as e:
        ex_type = type(e).__name__
        err = e if ex_type == "AssistantErr" else _["general_3"].format(ex_type)
        return await mystic.edit_text(err)

    return await mystic.delete()


@app.on_callback_query(filters.regex("remove_playlist") & ~BANNED_USERS)
@languageCB
async def del_plist(client, CallbackQuery, _):
    callback_data = CallbackQuery.data.strip()
    videoid = callback_data.split(None, 1)[1]
    deleted = await delete_playlist(CallbackQuery.from_user.id, videoid)
    if deleted:
        try:
            await CallbackQuery.answer(_["playlist_11"], show_alert=True)
        except Exception:
            pass
    else:
        try:
            return await CallbackQuery.answer(_["playlist_12"], show_alert=True)
        except Exception:
            return

    return await edit_rich(
        CallbackQuery.message.chat.id,
        CallbackQuery.message.id,
        rich_note_lines(_['playlist_23']),
    )


@app.on_callback_query(filters.regex("add_playlist") & ~BANNED_USERS)
@languageCB
async def add_playlist(client, CallbackQuery, _):
    callback_data = CallbackQuery.data.strip()
    videoid = callback_data.split(None, 1)[1]
    user_id = CallbackQuery.from_user.id
    _check = await get_playlist(user_id, videoid)
    if _check:
        try:
            return await CallbackQuery.answer(_["playlist_8"], show_alert=True)
        except Exception:
            return
    _count = await get_playlist_names(user_id)
    count = len(_count)
    if count == SERVER_PLAYLIST_LIMIT:
        try:
            return await CallbackQuery.answer(
                _["playlist_9"].format(SERVER_PLAYLIST_LIMIT),
                show_alert=True,
            )
        except Exception:
            return
    (
        title,
        duration_min,
        duration_sec,
        thumbnail,
        vidid,
    ) = await Platform.youtube.details(videoid, True)
    title = (title[:50]).title()
    plist = {
        "videoid": vidid,
        "title": title,
        "duration": duration_min,
    }
    await save_playlist(user_id, videoid, plist)
    try:
        title = (title[:30]).title()
        return await CallbackQuery.answer(
            _["playlist_10"].format(title), show_alert=True
        )
    except Exception:
        return


@app.on_callback_query(filters.regex("del_playlist") & ~BANNED_USERS)
@languageCB
async def del_plist_cb(client, CallbackQuery, _):
    callback_data = CallbackQuery.data.strip()
    videoid = callback_data.split(None, 1)[1]
    user_id = CallbackQuery.from_user.id
    deleted = await delete_playlist(CallbackQuery.from_user.id, videoid)
    if deleted:
        try:
            await CallbackQuery.answer(_["playlist_11"], show_alert=True)
        except Exception:
            pass
    else:
        try:
            return await CallbackQuery.answer(_["playlist_12"], show_alert=True)
        except Exception:
            return
    keyboard, count = await get_keyboard_html(_, user_id)
    return await edit_rich(
        CallbackQuery.message.chat.id,
        CallbackQuery.message.id,
        rich_note_lines(_['playlist_7'].format(count)) + keyboard,
    )


@app.on_callback_query(filters.regex("delete_whole_playlist") & ~BANNED_USERS)
@languageCB
async def del_whole_playlist(client, CallbackQuery, _):
    _playlist = await get_playlist_names(CallbackQuery.from_user.id)
    try:
        await CallbackQuery.answer(_["playlist_25"], show_alert=True)
    except Exception:
        pass
    for x in _playlist:
        await delete_playlist(CallbackQuery.from_user.id, x)
    return await edit_rich(
        CallbackQuery.message.chat.id,
        CallbackQuery.message.id,
        rich_note_lines(_['playlist_13']),
    )


@app.on_callback_query(filters.regex("get_playlist_playmode") & ~BANNED_USERS)
@languageCB
async def get_playlist_playmode_(client, CallbackQuery, _):
    try:
        await CallbackQuery.answer()
    except Exception:
        pass
    await edit_rich(
        CallbackQuery.message.chat.id,
        CallbackQuery.message.id,
        rich_note_lines(_['playlist_4']) + get_playlist_markup(_),
    )


@app.on_callback_query(filters.regex("home_play") & ~BANNED_USERS)
@languageCB
async def home_play_(client, CallbackQuery, _):
    try:
        await CallbackQuery.answer()
    except Exception:
        pass
    await edit_rich(
        CallbackQuery.message.chat.id,
        CallbackQuery.message.id,
        rich_note_lines(_['playlist_4']) + botplaylist_markup(_),
    )


@app.on_callback_query(filters.regex("delete_warning") & ~BANNED_USERS)
@languageCB
async def delete_warning_message(client, CallbackQuery, _):
    try:
        await CallbackQuery.answer()
    except Exception:
        pass
    return await edit_rich(
        CallbackQuery.message.chat.id,
        CallbackQuery.message.id,
        rich_note_lines(_['playlist_14']) + warning_markup(_),
    )


@app.on_callback_query(filters.regex("del_back_playlist") & ~BANNED_USERS)
@languageCB
async def del_back_playlist(client, CallbackQuery, _):
    user_id = CallbackQuery.from_user.id
    _playlist = await get_playlist_names(user_id)
    if _playlist:
        try:
            await CallbackQuery.answer(_["playlist_2"], show_alert=True)
        except Exception:
            pass
    else:
        try:
            return await CallbackQuery.answer(_["playlist_3"], show_alert=True)
        except Exception:
            return
    keyboard, count = await get_keyboard_html(_, user_id)
    return await edit_rich(
        CallbackQuery.message.chat.id,
        CallbackQuery.message.id,
        rich_note_lines(_['playlist_7'].format(count)) + keyboard,
    )
