"""Connecting Telegram and Discord with as little typing as possible: the guides in Settings
ask the services themselves instead of the player.

A bot token says which bot it is (so the app can open the chat with it), the newest message to
that bot says the chat ID, a webhook says its channel, and a Discord bot token says the
application's ID (so the invite link is made here, not in the Developer Portal) and whether
the Message Content switch is on. Every function takes its HTTP call as an argument so the
tests need no network; they raise Refused(i18n key) when the service says no."""

import re

import requests

from .remote import DISCORD_API, find_chat_id

TELEGRAM_API = "https://api.telegram.org"
BOTFATHER = "https://t.me/BotFather"
DISCORD_PORTAL = "https://discord.com/developers/applications"
TIMEOUT = 15

WEBHOOK = re.compile(r"^https://(?:canary\.|ptb\.)?discord(?:app)?\.com/api(?:/v\d+)?/webhooks/\d+/[\w-]+/?$")
# View Channels, Send Messages, Attach Files, Read Message History: what the commands need
BOT_PERMISSIONS = 1024 + 2048 + 32768 + 65536
# "Message Content Intent" on the Bot page (the second bit is the same switch for bots in 100+ servers)
MESSAGE_CONTENT = (1 << 19) | (1 << 18)


class Refused(Exception):
    """The service didn't accept what was given; the message is an i18n key."""


def _json(response):
    try:
        return response.json()
    except ValueError:
        return {}


# --- Telegram -------------------------------------------------------------------------------

def telegram_bot(token, get=requests.get):
    """The bot's username (no @) for this token."""
    if not re.fullmatch(r"\d+:[\w-]{30,}", token or ""):
        raise Refused("connect.tg_token_shape")
    try:
        body = _json(get(f"{TELEGRAM_API}/bot{token}/getMe", timeout=TIMEOUT))
    except requests.exceptions.RequestException:
        raise Refused("connect.no_network")
    if not body.get("ok"):
        raise Refused("connect.tg_token_refused")
    return (body.get("result") or {}).get("username") or ""


def telegram_chat(token, get=requests.get):
    """(chat id, name) of whoever wrote to the bot last, or (None, "") while nobody has."""
    try:
        return find_chat_id(token, get)
    except (requests.exceptions.RequestException, ValueError):
        return None, ""


def telegram_send(token, chat_id, text, post=requests.post):
    try:
        return bool(post(f"{TELEGRAM_API}/bot{token}/sendMessage", json={"chat_id": chat_id, "text": text},
                         timeout=TIMEOUT).ok)
    except requests.exceptions.RequestException:
        return False


# --- Discord: the webhook the report goes to -----------------------------------------------------

def discord_webhook(url, get=requests.get):
    """{"name", "channel_id"} of a webhook URL. The URL is its own password, so asking needs
    no sign-in."""
    url = (url or "").strip()
    if not WEBHOOK.match(url):
        raise Refused("connect.dc_webhook_shape")
    try:
        response = get(url, timeout=TIMEOUT)
    except requests.exceptions.RequestException:
        raise Refused("connect.no_network")
    body = _json(response)
    if not response.ok or not body.get("id"):
        raise Refused("connect.dc_webhook_refused")
    return {"name": body.get("name") or "", "channel_id": str(body.get("channel_id") or "")}


def discord_card(url, text, colour, post=requests.post):
    """Post the same kind of card the report arrives in."""
    try:
        return bool(post(url, json={"embeds": [{"title": "Gachashift", "description": text, "color": colour}]},
                         timeout=TIMEOUT).ok)
    except requests.exceptions.RequestException:
        return False


# --- Discord: a bot of the player's own, for commands --------------------------------------------

def _bot_headers(token):
    return {"Authorization": f"Bot {token}",
            "User-Agent": "DiscordBot (https://github.com/Lvin0507/Gachashift, 1)"}


def discord_bot(token, get=requests.get):
    """{"id", "name", "reads_messages"} of the application behind a bot token."""
    token = (token or "").strip()
    if len(token) < 50 or " " in token:
        raise Refused("connect.dc_token_shape")
    try:
        response = get(f"{DISCORD_API}/applications/@me", headers=_bot_headers(token), timeout=TIMEOUT)
    except requests.exceptions.RequestException:
        raise Refused("connect.no_network")
    body = _json(response)
    if not response.ok or not body.get("id"):
        raise Refused("connect.dc_token_refused")
    name = (body.get("bot") or {}).get("username") or body.get("name") or ""
    return {"id": str(body["id"]), "name": name,
            "reads_messages": bool(int(body.get("flags") or 0) & MESSAGE_CONTENT)}


def discord_invite(application_id):
    """The link that adds the bot to a server with just the rights the commands need."""
    return (f"https://discord.com/oauth2/authorize?client_id={application_id}"
            f"&scope=bot&permissions={BOT_PERMISSIONS}")


def discord_sees(token, channel_id, get=requests.get):
    """True when the bot can see the channel (it has been added to that server)."""
    if not re.fullmatch(r"\d{15,22}", channel_id or ""):
        return False
    try:
        return bool(get(f"{DISCORD_API}/channels/{channel_id}", headers=_bot_headers(token), timeout=TIMEOUT).ok)
    except requests.exceptions.RequestException:
        return False


def discord_say(token, channel_id, text, post=requests.post):
    try:
        return bool(post(f"{DISCORD_API}/channels/{channel_id}/messages", headers=_bot_headers(token),
                         json={"content": text}, timeout=TIMEOUT).ok)
    except requests.exceptions.RequestException:
        return False
