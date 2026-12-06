
# All rights reserved.
#
# Rich-message start/help (Bot API 10.3) — HTML fragments.
#

from typing import Union

from config import GITHUB_REPO, OWNER_ID, START_IMG_URL, SUPPORT_CHANNEL, SUPPORT_GROUP
from VenomX import app
from VenomX.utils.rich_msg import (
    rich_note,
    pemoji,
    rich_button,
    rich_button_row,
    rich_esc,
    rich_heading,
    rich_img,
    rich_url_button,
)


def linked_bot() -> str:
    name = rich_esc(app.name or "VenomMusic")
    if app.username:
        return f'<a href="https://t.me/{app.username}">{name}</a>'
    return name


async def private_start_card(_):
    try:
        owner = OWNER_ID[0]
        await app.resolve_peer(owner)
    except Exception:
        owner = None

    intro = rich_esc(_["start_1"]).replace("{0}", linked_bot())
    paragraphs = [part.strip() for part in intro.split("\n\n") if part.strip()]
    body = rich_img(START_IMG_URL)
    body += rich_heading(f'{pemoji("🎵")} {rich_esc(app.name or "VenomMusic")}', level=3)
    body += rich_note(f"{pemoji('✨')} {rich_esc(_['start_tagline'])}")
    if paragraphs:
        body += rich_note(f"{pemoji('👋')} {paragraphs[0]}")
    if len(paragraphs) > 1:
        description = "<br><br>".join(paragraphs[1:])
        body += rich_note(description)
    return body + private_panel(_, app.username, owner)


def _support_rows(_):
    rows = []
    if SUPPORT_CHANNEL and SUPPORT_GROUP:
        rows.append(
            rich_button_row(
                rich_url_button(f"{pemoji('📢')} {_['S_B_4']}", f"{SUPPORT_CHANNEL}"),
                rich_url_button(f"{pemoji('💬')} {_['S_B_3']}", f"{SUPPORT_GROUP}"),
            )
        )
    else:
        if SUPPORT_CHANNEL:
            rows.append(rich_button_row(rich_url_button(f"{pemoji('📢')} {_['S_B_4']}", f"{SUPPORT_CHANNEL}")))
        if SUPPORT_GROUP:
            rows.append(rich_button_row(rich_url_button(f"{pemoji('💬')} {_['S_B_3']}", f"{SUPPORT_GROUP}")))
    return "".join(rows)


def start_pannel(_):
    rows = rich_button_row(
        rich_url_button(f"{pemoji('⭐')} {_['S_B_1']}", f"https://t.me/{app.username}?start=help"),
        rich_button(f"{pemoji('⚙')} {_['S_B_2']}", callback_data="settings_helper"),
    )
    return rows + _support_rows(_)


def private_panel(_, BOT_USERNAME, OWNER: Union[bool, int] = None):
    rows = rich_button_row(
        rich_button(f"{pemoji('🚀')} {_['S_B_8']}", callback_data="settings_back_helper"),
    )
    rows += _support_rows(_)
    rows += rich_button_row(
        rich_url_button(f"{pemoji('🧲')} {_['S_B_5']}", f"https://t.me/{BOT_USERNAME}?startgroup=true"),
    )
    if GITHUB_REPO and OWNER:
        rows += rich_button_row(
            rich_url_button(f"{pemoji('👑')} {_['S_B_7']}", f"tg://user?id={OWNER}"),
            rich_url_button(f"{pemoji('🖥')} {_['S_B_6']}", f"{GITHUB_REPO}"),
        )
    else:
        if GITHUB_REPO:
            rows += rich_button_row(
                rich_url_button(f"{pemoji('🖥')} {_['S_B_6']}", f"{GITHUB_REPO}"),
            )
        if OWNER:
            rows += rich_button_row(
                rich_url_button(f"{pemoji('👑')} {_['S_B_7']}", f"tg://user?id={OWNER}"),
            )
    rows += rich_button_row(
        rich_button(f"{pemoji('🌐')} {_['ST_B_6']}", callback_data="LG"),
    )
    return rows


def support_group_markup(_):
    return rich_button_row(
        rich_url_button(f"{pemoji('💬')} {_['S_B_3']}", SUPPORT_GROUP),
    )


def help_back_markup(_):
    return rich_button_row(
        rich_button(f"{pemoji('🚀')} {_['BACK_BUTTON']}", callback_data="settings_back_helper"),
        rich_button(f"{pemoji('❌')} {_['CLOSE_BUTTON']}", callback_data="close", style="danger"),
    )


def private_help_panel(_):
    return rich_button_row(
        rich_url_button(f"{pemoji('⭐')} {_['S_B_1']}", f"https://t.me/{app.username}?start=help"),
    )
