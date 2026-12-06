
# All rights reserved.
#

from pyrogram import filters
from pyrogram.types import Message

from strings import command

from config import BANNED_USERS
from VenomX import app
from VenomX.core.call import Ayush
from VenomX.utils.database import is_muted, mute_off, mute_on
from VenomX.utils.decorators import AdminRightsCheck
from VenomX.utils.rich_cards import (
    already_muted_card,
    already_unmuted_card,
    mute_card,
    send_card,
    unmute_card,
)


@app.on_message(command("MUTE_COMMAND") & filters.group & ~BANNED_USERS)
@AdminRightsCheck
async def mute_admin(cli, message: Message, _, chat_id):
    if not len(message.command) == 1 or message.reply_to_message:
        return
    mention = message.from_user.mention
    if await is_muted(chat_id):
        return await send_card(
            message,
            already_muted_card(_, chat_id),
            _["admin_5"],
        )
    await mute_on(chat_id)
    await Ayush.mute_stream(chat_id)
    await send_card(
        message,
        mute_card(_, chat_id, user=message.from_user),
        _["admin_6"].format(mention),
    )


@app.on_message(command("UNMUTE_COMMAND") & filters.group & ~BANNED_USERS)
@AdminRightsCheck
async def unmute_admin(Client, message: Message, _, chat_id):
    if not len(message.command) == 1 or message.reply_to_message:
        return
    mention = message.from_user.mention
    if not await is_muted(chat_id):
        return await send_card(
            message,
            already_unmuted_card(_, chat_id),
            _["admin_7"],
        )
    await mute_off(chat_id)
    await Ayush.unmute_stream(chat_id)
    await send_card(
        message,
        unmute_card(_, chat_id, user=message.from_user),
        _["admin_8"].format(mention),
    )
