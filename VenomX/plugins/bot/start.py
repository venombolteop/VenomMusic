
# All rights reserved.
#
# Start module — rich-message cards (Bot API 10.3) + Venom branding.
#

import asyncio
import time

from py_yt import VideosSearch
from pyrogram import filters
from pyrogram.enums import ChatType
from pyrogram.types import Message

import config
from config import BANNED_USERS, START_IMG_URL
from strings import command, get_string
from VenomX import Platform, app
from VenomX.misc import SUDOERS, _boot_
from VenomX.plugins.bot.help import paginate_modules
from VenomX.plugins.play.playlist import del_plist_msg
from VenomX.plugins.sudo.sudoers import sudoers_list
from VenomX.utils.database import (
    add_served_chat,
    add_served_user,
    blacklisted_chats,
    get_assistant,
    get_lang,
    get_userss,
    is_on_off,
    is_served_private_chat,
)
from VenomX.utils.decorators.language import LanguageStart
from VenomX.utils.formatters import get_readable_time
from VenomX.utils.functions import MARKDOWN, WELCOMEHELP
from VenomX.utils.inline.start import linked_bot, private_start_card, start_pannel
from VenomX.utils.rich_msg import (
    edit_any,
    edit_rich,
    pemoji,
    rich_button,
    rich_button_row,
    rich_url_button,
    rich_esc,
    rich_heading,
    rich_img,
    send_note,
    send_rich,
)

loop = asyncio.get_running_loop()


def _logger_user(user) -> str:
    """Identity block for logger messages: name, username, id.

    Rich-message notes cannot render <a href="tg://user…"> mentions (the tag
    shows up as raw text), so the name links to the t.me profile when a
    username exists and stays plain text otherwise. The username is the
    searchable identifier; printing only the first name was spoofable.
    """
    name = rich_esc(user.first_name or "ᴜɴᴋɴᴏᴡɴ")
    if user.username:
        _uname_str = rich_esc(user.username)
        user_line = f'<a href="https://t.me/{_uname_str}">{name}</a>'
        uname_line = f"@{_uname_str}"
    else:
        user_line = name
        uname_line = "ɴᴏ ᴜꜱᴇʀɴᴀᴍᴇ"
    return (
        "<table bordered striped compact>"
        f"<tr><td>{pemoji('👤')} ᴜꜱᴇʀ</td><td>{user_line}</td></tr>"
        f"<tr><td>{pemoji('🔗')} ᴜꜱᴇʀɴᴀᴍᴇ</td><td>{uname_line}</td></tr>"
        f"<tr><td>{pemoji('🆔')} ɪᴅ</td><td><code>{user.id}</code></td></tr>"
        "</table>"
    )


@app.on_message(command("START_COMMAND") & filters.private & ~BANNED_USERS)
@LanguageStart
async def start_comm(client, message: Message, _):
    chat_id = message.chat.id
    await add_served_user(message.from_user.id)
    if len(message.text.split()) > 1:
        name = message.text.split(None, 1)[1]
        if name[0:4] == "help":
            body = rich_img(START_IMG_URL) if config.START_IMG_URL else ""
            body += (
                f"<blockquote>{rich_esc(_['help_1']).replace(chr(10), '<br>')}"
                "</blockquote>"
            )
            body += await paginate_modules(0, chat_id, close=True)
            return await send_rich(chat_id, body)
        if name[0:4] == "song":
            await send_rich(
                chat_id,
                rich_heading(
                    f'{pemoji("🎵")} ꜱᴏɴɢ ᴘʟᴀʏʙᴀᴄᴋ', level=4
                )
                + f"<blockquote>{rich_esc(_['song_2']).replace(chr(10), '<br>')}</blockquote>",
            )
            return
        if name == "mkdwn_help":
            await send_rich(
                chat_id,
                rich_heading(f'{pemoji("🧾")} ᴛᴇxᴛ ꜰᴏʀᴍᴀᴛ ɴᴏᴛᴇꜱ', level=4)
                + f"<pre>{rich_esc(MARKDOWN)}</pre>",
            )
        if name == "greetings":
            await send_rich(
                chat_id,
                rich_heading(f'{pemoji("✨")} ᴇᴄᴏ-ᴡᴇʟᴄᴏᴍᴇ ᴠɪʙᴇꜱ', level=4)
                + f"<pre>{rich_esc(WELCOMEHELP)}</pre>",
            )
        if name[0:3] == "sta":
            mid = await send_rich(
                chat_id,
                rich_heading(f'{pemoji("⏳")} ᴄᴏʟʟᴇᴄᴛɪɴɢ ʏᴏᴜʀ ꜱᴛᴀᴛꜱ...', level=4),
            )
            stats = await get_userss(message.from_user.id)
            tot = len(stats)
            if not stats:
                await asyncio.sleep(1)
                return await edit_rich(
                    chat_id, mid,
                    f"<blockquote>{rich_esc(_['ustats_1'])}</blockquote>",
                )

            def get_stats():
                msg = ""
                limit = 0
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
                tota = 0
                videoid = None
                for vidid, count in list_arranged.items():
                    tota += count
                    if limit == 10:
                        continue
                    if limit == 0:
                        videoid = vidid
                    limit += 1
                    details = stats.get(vidid)
                    title = (details["title"][:35]).title()
                    if vidid == "telegram":
                        msg += f"{pemoji('🔗')} ᴛᴇʟᴇɢʀᴀᴍ ꜰɪʟᴇꜱ  {count}x \n"
                    else:
                        msg += f"{pemoji('🔗')} {rich_esc(title)}  {count}x \n"
                msg = rich_esc(_["ustats_2"].format(tot, tota, limit)) + msg
                return videoid, msg

            try:
                got = await loop.run_in_executor(None, get_stats)
            except Exception as e:
                print(e)
                return
            if got is None:
                return await edit_rich(
                    chat_id, mid,
                    f"<blockquote>{rich_esc(_['ustats_1'])}</blockquote>",
                )
            videoid, msg = got
            thumbnail = await Platform.youtube.thumbnail(videoid, True)
            body = rich_img(thumbnail)
            body += rich_heading(
                f'{pemoji("📊")} ᴛᴏᴘ ᴛʀᴀᴄᴋꜱ', level=4
            )
            body += f"<blockquote>{msg.replace(chr(10), '<br>')}</blockquote>"
            await edit_rich(chat_id, mid, body)
            return
        if name[0:3] == "sud":
            await sudoers_list(client=client, message=message, _=_)
            await asyncio.sleep(1)
            if await is_on_off(config.LOG):
                return await send_rich(
                    config.LOGGER_ID,
                    rich_heading(
                        f'{pemoji("🧮")} #Sudolist_Open', level=4
                    )
                    + f"<aside>{pemoji('✨')} <i>Sudo users list opened.</i></aside>"
                    + _logger_user(message.from_user),
                )
            return
        if name[0:3] == "lyr":
            query = (str(name)).replace("lyrics_", "", 1)
            lyrical = config.lyrical
            lyrics = lyrical.get(query)
            if lyrics:
                await Platform.telegram.send_split_text(message, lyrics)
                return
            else:
                await send_rich(
                    chat_id,
                    rich_heading(
                        f'{pemoji("❌")} ʟʏʀɪᴄꜱ ɴᴏᴛ ꜰᴏᴜɴᴅ', level=4
                    )
                    + f"<blockquote>{rich_esc('Failed to get lyrics.')}</blockquote>",
                )
                return
        if name[0:3] == "del":
            await del_plist_msg(client=client, message=message, _=_)
            await asyncio.sleep(1)
        if name[0:3] == "inf":
            mid = await send_rich(
                chat_id,
                rich_heading(f'{pemoji("⏳")} ᴄᴏʟʟᴇᴄᴛɪɴɢ ɪɴꜰᴏ...', level=4),
            )
            query = (str(name)).replace("info_", "", 1)
            query = f"https://www.youtube.com/watch?v={query}"
            results = VideosSearch(query, limit=1)
            try:
                search_result = (
                    await asyncio.wait_for(results.next(), 15)
                ).get("result") or []
            except asyncio.TimeoutError:
                search_result = []
            if not search_result:
                await edit_rich(
                    chat_id,
                    mid,
                    rich_heading(
                        f'{pemoji("❌")} ᴛʀᴀᴄᴋ ɴᴏᴛ ꜰᴏᴜɴᴅ', level=4
                    )
                    + f"<blockquote>{rich_esc('ᴜɴᴀʙʟᴇ ᴛᴏ ꜰɪɴᴅ ᴛʜᴀᴛ ᴛʀᴀᴄᴋ ᴏɴ ʏᴏᴜᴛᴜʙᴇ.')}</blockquote>",
                )
                return
            for result in search_result:
                title = result["title"]
                duration = result["duration"]
                views = result["viewCount"]["short"]
                thumbnail = result["thumbnails"][0]["url"].split("?")[0]
                channellink = result["channel"]["link"]
                channel = result["channel"]["name"]
                link = result["link"]
                published = result["publishedTime"]
            body = rich_img(thumbnail)
            body += rich_heading(
                f'{pemoji("🎬")} {rich_esc(title)}', level=4
            )
            body += (
                "<table bordered striped compact>"
                f"<tr><td>{pemoji('⏳')} ᴅᴜʀᴀᴛɪᴏɴ</td>"
                f"<td>{rich_esc(duration)}</td></tr>"
                f"<tr><td>{pemoji('👀')} ᴠɪᴇᴡꜱ</td>"
                f"<td>{rich_esc(views)}</td></tr>"
                f"<tr><td>{pemoji('⏰')} ᴘᴜʙʟɪꜱʜᴇᴅ</td>"
                f"<td>{rich_esc(published)}</td></tr>"
                f"<tr><td>{pemoji('🎥')} ᴄʜᴀɴɴᴇʟ</td>"
                f"<td>{rich_esc(channel)}</td></tr>"
                "</table>"
            )
            body += rich_button_row(
                rich_url_button(f"{pemoji('👀')} ᴡᴀᴛᴄʜ ᴏɴ ʏᴏᴜᴛᴜʙᴇ", link, style="primary"),
                rich_button(f"{pemoji('❌')} ᴄʟᴏꜱᴇ", callback_data="close", style="danger"),
            )
            await edit_rich(chat_id, mid, body)
            await asyncio.sleep(1)
            if await is_on_off(config.LOG):
                return await send_rich(
                    config.LOGGER_ID,
                    rich_heading(
                        f'{pemoji("🚀")} #Track_Info', level=4
                    )
                    + f"<aside>{pemoji('🎬')} <i>{rich_esc(title)}</i></aside>"
                    + _logger_user(message.from_user),
                )
    else:
        if not await send_rich(chat_id, await private_start_card(_)):
            await message.reply_text(_["start_1"].format(app.name or "VenomMusic"))

        if await is_on_off(config.LOG):
            return await send_rich(
                config.LOGGER_ID,
                rich_heading(
                    f'{pemoji("👋")} #New_Start', level=4
                )
                + f"<aside>{pemoji('✨')} <i>A new user just started the bot.</i></aside>"
                + _logger_user(message.from_user),
            )


@app.on_message(command("START_COMMAND") & filters.group & ~BANNED_USERS)
@LanguageStart
async def testbot(client, message: Message, _):
    uptime = int(time.time() - _boot_)
    chat_id = message.chat.id
    await send_note(chat_id, _["start_7"].format(get_readable_time(uptime)))

    return await add_served_chat(message.chat.id)


@app.on_message(filters.new_chat_members, group=-1)
async def welcome(client, message: Message):
    chat_id = message.chat.id
    if config.PRIVATE_BOT_MODE == str(True):
        if not await is_served_private_chat(message.chat.id):
            await send_note(
                chat_id,
                "**ᴛʜɪꜱ ʙᴏᴛ'ꜱ ᴘʀɪᴠᴀᴛᴇ ᴍᴏᴅᴇ ʜᴀꜱ ʙᴇᴇɴ ᴇɴᴀʙʟᴇᴅ ᴏɴʟʏ ᴍʏ ᴏᴡɴᴇʀ ᴄᴀɴ ᴜꜱᴇ ᴛʜɪꜱ ɪꜰ ᴡᴀɴᴛ ᴛᴏ ᴜꜱᴇ ᴛʜɪꜱ ɪɴ ʏᴏᴜʀ ᴄʜᴀᴛ ꜱᴏ ꜱᴀʏ ᴛᴏ ᴍʏ ᴏᴡɴᴇʀ ᴛᴏ ᴀᴜᴛʜᴏʀɪᴢᴇ ʏᴏᴜʀ ᴄʜᴀᴛ."
            )
            return await app.leave_chat(message.chat.id)
    else:
        await add_served_chat(chat_id)
    for member in message.new_chat_members:
        try:
            language = await get_lang(message.chat.id)
            _ = get_string(language)
            if member.id == app.id:
                chat_type = message.chat.type
                if chat_type != ChatType.SUPERGROUP:
                    await send_note(chat_id, _["start_5"])
                    return await app.leave_chat(message.chat.id)
                if chat_id in await blacklisted_chats():
                    await send_note(
                        chat_id,
                        _["start_6"].format(
                            f"https://t.me/{app.username}?start=sudolist"
                        ),
                    )
                    return await app.leave_chat(chat_id)
                userbot = await get_assistant(message.chat.id)
                out = start_pannel(_)
                bot_link = linked_bot()
                text = rich_esc(_["start_2"]).format(
                    bot_link,
                    rich_esc(userbot.username or "—"),
                    userbot.id,
                )
                body = rich_heading(
                    f'{pemoji("🎵")} {rich_esc(app.name or "VenomMusic")}',
                    level=3,
                )
                body += (
                    f"<aside>{pemoji('👋')} <i>Thanks for adding me to this "
                    "group. I am ready to stream music in your voice chat.</i></aside>"
                )
                body += "<blockquote>" + text.replace(
                    "\n", "<br>"
                ) + "</blockquote>"
                body += out
                await send_rich(chat_id, body)
            if member.id in config.OWNER_ID:
                return await send_note(
                    chat_id,
                    _["start_3"].format(app.mention, member.mention),
                )
            if member.id in SUDOERS:
                return await send_note(
                    chat_id,
                    _["start_4"].format(app.mention, member.mention),
                )
            return
        except:

            return
