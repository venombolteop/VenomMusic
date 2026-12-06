
# All rights reserved.
#

import random

from pyrogram import filters
from pyrogram.types import Message

from config import BANNED_USERS
from strings import command
from VenomX import app
from VenomX.misc import db
from VenomX.utils.decorators import AdminRightsCheck
from VenomX.utils.rich_cards import send_card, shuffle_card
from VenomX.utils.rich_msg import reply_note, status_card


@app.on_message(command("SHUFFLE_COMMAND") & filters.group & ~BANNED_USERS)
@AdminRightsCheck
async def admins(Client, message: Message, _, chat_id):
    if not len(message.command) == 1:
        return await reply_note(message, _["general_2"])
    check = db.get(chat_id)
    if not check:
        return await reply_note(message, _["admin_21"])
    try:
        popped = check.pop(0)
    except Exception:
        return await reply_note(message, _["admin_22"])
    check = db.get(chat_id)
    if not check:
        check.insert(0, popped)
        return await reply_note(message, _["admin_22"])
    random.shuffle(check)
    check.insert(0, popped)
    return await send_card(
        message,
        shuffle_card(_, chat_id, user=message.from_user, count=len(check)),
        fallback=_["admin_23"].format(message.from_user.mention),
    )
