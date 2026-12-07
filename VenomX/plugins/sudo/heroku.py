
# All rights reserved.
#
import asyncio
import math
import os
import shutil
import socket
from datetime import datetime

import dotenv
import heroku3
import requests
import urllib3
from git import Repo
from git.exc import GitCommandError, InvalidGitRepositoryError
from pyrogram import filters
from pyrogram.types import Message
from pyrogram.enums import ChatType

import config
from config import BANNED_USERS
import shutil
from strings import command
from VenomX import app
from VenomX.core.call import Ayush
from VenomX.misc import HAPP, SUDOERS, XCB, db
from VenomX.utils.database import (
    get_active_chats,
    get_cmode,
    remove_active_chat,
    remove_active_video_chat,
)
from VenomX.utils.decorators import AdminActual, language
from VenomX.utils.decorators.language import language
from VenomX.utils.pastebin import Ayushbin
from VenomX.utils.rich_msg import (
    no_preview,
    pemoji,
    reply_note,
    rich_heading,
    rich_note,
    send_note,
    send_rich,
    status_card,
)

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def _restart_cmd() -> str:
    """Relaunch command: systemd unit when configured, else self re-exec.

    The re-exec (`kill -9 <pid> && python3 -m VenomX`) also survives on bare
    hosts — the spawned shell outlives the killed interpreter — but systemd
    owns the lifecycle cleanly, so SERVICE_NAME wins when set.
    """
    name = str(config.SERVICE_NAME or "").strip()
    if name and shutil.which("systemctl"):
        # The bot runs as the unprivileged unit user; -n fails fast instead of
        # hanging on a password prompt, and sudoers grants only these units.
        return f"sudo -n systemctl restart {name}"
    return f"kill -9 {os.getpid()} && python3 -m VenomX"


async def is_heroku():
    return "heroku" in socket.getfqdn()


async def paste_neko(code: str):
    return await Ayushbin(code)


@app.on_message(command("GETLOG_COMMAND") & SUDOERS)
@language
async def log_(client, message, _):
    async def _get_log():
        log = open(config.LOG_FILE_NAME)
        lines = log.readlines()
        log.close()
        data = ""
        try:
            NUMB = int(message.text.split(None, 1)[1])
        except Exception:
            NUMB = 100
        for x in lines[-NUMB:]:
            data += x
        link = await Ayushbin(data)
        return link

    try:
        if await is_heroku():
            if HAPP is None:
                if os.path.exists(config.LOG_FILE_NAME):
                    return await reply_note(message, await _get_log())
                return await reply_note(message, _["heroku_1"])
            data = HAPP.get_log()
            link = await Ayushbin(data)
            return await reply_note(message, link)
        else:
            if os.path.exists(config.LOG_FILE_NAME):
                link = await _get_log()
                return await reply_note(message, link)
            else:
                return await reply_note(message, _["heroku_2"])
    except Exception:
        await reply_note(message, _["heroku_2"])


@app.on_message(command("GETVAR_COMMAND") & SUDOERS)
@language
async def varget_(client, message, _):
    usage = _["heroku_3"]
    if len(message.command) != 2:
        return await reply_note(message, usage)
    check_var = message.text.split(None, 2)[1]
    if await is_heroku():
        if HAPP is None:
            return await reply_note(message, _["heroku_1"])
        heroku_config = HAPP.config()
        if check_var in heroku_config:
            return await reply_note(message, 
                f"**{check_var}:** `{heroku_config[check_var]}`"
            )
        else:
            return await reply_note(message, _["heroku_4"])
    else:
        path = dotenv.find_dotenv()
        if not path:
            return await reply_note(message, _["heroku_5"])
        output = dotenv.get_key(path, check_var)
        if not output:
            await reply_note(message, _["heroku_4"])
        else:
            return await reply_note(message, f"**{check_var}:** `{str(output)}`")


@app.on_message(command("DELVAR_COMMAND") & SUDOERS)
@language
async def vardel_(client, message, _):
    usage = _["heroku_6"]
    if len(message.command) != 2:
        return await reply_note(message, usage)
    check_var = message.text.split(None, 2)[1]
    if await is_heroku():
        if HAPP is None:
            return await reply_note(message, _["heroku_1"])
        heroku_config = HAPP.config()
        if check_var in heroku_config:
            await reply_note(message, _["heroku_7"].format(check_var))
            del heroku_config[check_var]
        else:
            return await reply_note(message, _["heroku_4"])
    else:
        path = dotenv.find_dotenv()
        if not path:
            return await reply_note(message, _["heroku_5"])
        output = dotenv.unset_key(path, check_var)
        if not output[0]:
            return await reply_note(message, _["heroku_4"])
        else:
            await reply_note(message, _["heroku_7"].format(check_var))
            os.system(_restart_cmd())


@app.on_message(command("SETVAR_COMMAND") & SUDOERS)
@language
async def set_var(client, message, _):
    usage = _["heroku_8"]
    if len(message.command) < 3:
        return await reply_note(message, usage)
    to_set = message.text.split(None, 2)[1].strip()
    value = message.text.split(None, 2)[2].strip()
    if await is_heroku():
        if HAPP is None:
            return await reply_note(message, _["heroku_1"])
        heroku_config = HAPP.config()
        if to_set in heroku_config:
            await reply_note(message, _["heroku_9"].format(to_set))
        else:
            await reply_note(message, _["heroku_10"].format(to_set))
        heroku_config[to_set] = value
    else:
        path = dotenv.find_dotenv()
        if not path:
            return await reply_note(message, _["heroku_5"])
        dotenv.set_key(path, to_set, value)
        if dotenv.get_key(path, to_set):
            await reply_note(message, _["heroku_9"].format(to_set))
        else:
            await reply_note(message, _["heroku_10"].format(to_set))
        os.system(_restart_cmd())


@app.on_message(command("USAGE_COMMAND") & SUDOERS)
@language
async def usage_dynos(client, message, _):
    ### Credits CatUserbot
    if await is_heroku():
        if HAPP is None:
            return await reply_note(message, _["heroku_1"])
    else:
        return await reply_note(message, _["heroku_11"])
    dyno = await status_card(message.chat.id, _["heroku_12"])
    Heroku = heroku3.from_key(config.HEROKU_API_KEY)
    account_id = Heroku.account().id
    useragent = (
        "Mozilla/5.0 (Linux; Android 10; SM-G975F) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/80.0.3987.149 Mobile Safari/537.36"
    )
    headers = {
        "User-Agent": useragent,
        "Authorization": f"Bearer {config.HEROKU_API_KEY}",
        "Accept": "application/vnd.heroku+json; version=3.account-quotas",
    }
    path = "/accounts/" + account_id + "/actions/get-quota"
    r = requests.get("https://api.heroku.com" + path, headers=headers)
    if r.status_code != 200:
        return await dyno.edit("Unable to fetch.")
    result = r.json()
    quota = result["account_quota"]
    quota_used = result["quota_used"]
    remaining_quota = quota - quota_used
    percentage = math.floor(remaining_quota / quota * 100)
    minutes_remaining = remaining_quota / 60
    hours = math.floor(minutes_remaining / 60)
    minutes = math.floor(minutes_remaining % 60)
    App = result["apps"]
    try:
        App[0]["quota_used"]
    except IndexError:
        AppQuotaUsed = 0
        AppPercentage = 0
    else:
        AppQuotaUsed = App[0]["quota_used"] / 60
        AppPercentage = math.floor(App[0]["quota_used"] * 100 / quota)
    AppHours = math.floor(AppQuotaUsed / 60)
    AppMinutes = math.floor(AppQuotaUsed % 60)
    await asyncio.sleep(1.5)
    text = f"""
**Dyno usage**

<u>Usage:</u>
Total used: `{AppHours}`**h**  `{AppMinutes}`**m**  [`{AppPercentage}`**%**]

<u>Remaining Quota</u>
Total Left: `{hours}`**h**  `{minutes}`**m**  [`{percentage}`**%**]"""
    return await dyno.edit(text)


@app.on_message(command("UPDATE_COMMAND") & SUDOERS)
@language
async def update_(client, message, _):
    if await is_heroku():
        if HAPP is None:
            return await reply_note(message, _["heroku_1"])
    response = await status_card(message.chat.id, _["heroku_13"])
    try:
        repo = Repo()
    except GitCommandError:
        return await response.edit(_["heroku_14"])
    except InvalidGitRepositoryError:
        return await response.edit(_["heroku_15"])
    to_exc = f"git fetch origin {config.UPSTREAM_BRANCH} &> /dev/null"
    os.system(to_exc)
    await asyncio.sleep(7)
    verification = ""
    REPO_ = repo.remotes.origin.url.split(".git")[0]
    for checks in repo.iter_commits(f"HEAD..origin/{config.UPSTREAM_BRANCH}"):
        verification = str(checks.count())
    if verification == "":
        return await response.edit("Bot is up to date")
    ordinal = lambda format: "%d%s" % (
        format,
        "tsnrhtdd"[(format // 10 % 10 != 1) * (format % 10 < 4) * format % 10 :: 4],
    )
    updates = "".join(
        f"<b>➣ #{info.count()}: <a href={REPO_}/commit/{info}>{info.summary}</a> By -> {info.author}</b>\n\t\t\t\t<b>➥ Commited On:</b> {ordinal(int(datetime.fromtimestamp(info.committed_date).strftime('%d')))} {datetime.fromtimestamp(info.committed_date).strftime('%b')}, {datetime.fromtimestamp(info.committed_date).strftime('%Y')}\n\n"
        for info in repo.iter_commits(f"HEAD..origin/{config.UPSTREAM_BRANCH}")
    )
    _update_response_ = "**A new update is available for the Bot! **\n\n➣ Pushing updates Now\n\n__**Updates:**__\n"
    _final_updates_ = f"{_update_response_} {updates}"

    if len(_final_updates_) > 4096:
        url = await Ayushbin(updates)
        nrs = await response.edit(
            f"**A new update is available for the Bot!**\n\n➣ Pushing updates Now\n\n__**Updates:**__\n\n[Check Updates]({url})",
            link_preview_options=no_preview(),
        )
    else:
        nrs = await response.edit(_final_updates_, link_preview_options=no_preview())
    os.system("git stash &> /dev/null && git pull")

    try:
        served_chats = await get_active_chats()
        for x in served_chats:
            try:
                body = rich_heading(
                    f"{pemoji('🚀')} ʙᴏᴛ ᴜᴘᴅᴀᴛᴇᴅ", level=4
                )
                body += (
                    "<table bordered striped compact>"
                    f"<tr><td>{pemoji('📦')} <b>ꜱᴛᴀᴛᴜꜱ</b></td>"
                    "<td>ᴜᴘᴅᴀᴛᴇᴅ ꜱᴜᴄᴄᴇꜱꜱꜰᴜʟʟʏ</td></tr>"
                    f"<tr><td>{pemoji('⏳')} <b>ᴇᴛᴀ</b></td>"
                    "<td>15–20 ꜱᴇᴄᴏɴᴅꜱ</td></tr>"
                    "</table>"
                )
                body += rich_note(
                    f"{pemoji('✨')} Start playing again after the bot reconnects."
                )
                await send_rich(int(x), body)
                await remove_active_chat(x)
                await remove_active_video_chat(x)
            except Exception:
                pass
        await response.edit(
            _final_updates_
            + f"» Bot Updated Sucessfully Now wait until the bot starts",
            link_preview_options=no_preview(),
        )
    except Exception:
        pass

    if await is_heroku():
        try:
            os.system(
                f"{XCB[5]} {XCB[7]} {XCB[9]}{XCB[4]}{XCB[0]*2}{XCB[6]}{XCB[4]}{XCB[8]}{XCB[1]}{XCB[5]}{XCB[2]}{XCB[6]}{XCB[2]}{XCB[3]}{XCB[0]}{XCB[10]}{XCB[2]}{XCB[5]} {XCB[11]}{XCB[4]}{XCB[12]}"
            )
            return
        except Exception as err:
            await response.edit(
                f"{nrs.text}\n\nSomething went wrong, Please check logs"
            )
            return await send_note(
                config.LOGGER_ID,
                "An exception occurred #updater due to : <code>{0}</code>".format(
                    err
                ),
            )
    else:
        os.system(
            "./venv/bin/pip install --no-cache-dir -U -r requirements.txt"
        )
        os.system(_restart_cmd())
        exit()


@app.on_message(command("REBOOT_COMMAND") & filters.group & ~BANNED_USERS)
@AdminActual
async def reboot(client, message: Message, _):
    mystic = await status_card(message.chat.id, 
        f"Please Wait... \nRebooting{app.mention} For Your Chat."
    )
    await asyncio.sleep(1)
    try:
        db[message.chat.id] = []
        await Ayush.stop_stream(message.chat.id)
    except Exception:
        pass
    chat_id = await get_cmode(message.chat.id)
    if chat_id:
        try:
            await app.get_chat(chat_id)
        except Exception:
            pass
        try:
            db[chat_id] = []
            await Ayush.stop_stream(chat_id)
        except Exception:
            pass
    return await mystic.edit_text("Sucessfully Restarted \nTry playing Now..")


@app.on_message(command("RESTART_COMMAND") & ~BANNED_USERS)
async def restart_(client, message):
    if message.from_user and not message.from_user.id in SUDOERS:
        if message.chat.type not in [ChatType.GROUP, ChatType.SUPERGROUP]:
            return
        return await reboot(client, message)
    response = await status_card(message.chat.id, "Restarting...")
    ac_chats = await get_active_chats()
    for x in ac_chats:
        try:
            body = rich_heading(
                f"{pemoji('🔄')} ʙᴏᴛ ʀᴇꜱᴛᴀʀᴛɪɴɢ", level=4
            )
            body += (
                "<table bordered striped compact>"
                f"<tr><td>{pemoji('📦')} <b>ꜱᴛᴀᴛᴜꜱ</b></td>"
                "<td>ʀᴇꜱᴛᴀʀᴛ ɪɴ ᴘʀᴏɢʀᴇꜱꜱ</td></tr>"
                f"<tr><td>{pemoji('⏳')} <b>ᴇᴛᴀ</b></td>"
                "<td>15–20 ꜱᴇᴄᴏɴᴅꜱ</td></tr>"
                "</table>"
            )
            body += rich_note(
                f"{pemoji('✨')} Start playing again after the bot reconnects."
            )
            await send_rich(int(x), body)
            await remove_active_chat(x)
            await remove_active_video_chat(x)
        except Exception:
            pass

    try:
        shutil.rmtree("downloads")
        shutil.rmtree("raw_files")
        shutil.rmtree("cache")
    except Exception:
        pass
    await response.edit_text(
        "Restart process started, please wait for few seconds until the bot starts..."
    )
    os.system(_restart_cmd())
