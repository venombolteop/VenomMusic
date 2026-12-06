
# All rights reserved.
#

from pyrogram import filters
from pyrogram.types import Message

from config import BANNED_USERS
from strings import command
from VenomX import app
from VenomX.core.call import Ayush
from VenomX.utils.database import is_music_playing, music_on
from VenomX.utils.decorators import AdminRightsCheck
from VenomX.utils.rich_cards import already_resumed_card, resume_card, send_card
from VenomX.utils.rich_msg import reply_note


@app.on_message(command("RESUME_COMMAND") & filters.group & ~BANNED_USERS)
@AdminRightsCheck
async def resume_com(cli, message: Message, _, chat_id):
    if not len(message.command) == 1:
        return await reply_note(message, _["general_2"])
    mention = message.from_user.mention
    if await is_music_playing(chat_id):
        return await send_card(
            message,
            already_resumed_card(_, chat_id),
            _["admin_3"],
        )
    await music_on(chat_id)
    await Ayush.resume_stream(chat_id)
    await send_card(
        message,
        resume_card(_, chat_id, user=message.from_user),
        _["admin_4"].format(mention),
    )
