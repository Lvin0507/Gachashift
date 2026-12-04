"""The Telegram / Discord guides ask the services instead of the player (connect.py). The
answers here are shaped like the real ones; nothing touches the network."""

import unittest

import requests

from gachashift import connect as C

TG_TOKEN = "123456789:" + "A" * 35
DC_TOKEN = "M" * 26 + "." + "G" * 6 + "." + "x" * 38
WEBHOOK = "https://discord.com/api/webhooks/1234567890123456789/abc-DEF_123"


class Answer:
    def __init__(self, body=None, ok=True):
        self.body, self.ok = body, ok

    def json(self):
        if self.body is None:
            raise ValueError("not json")
        return self.body


def answers(*replies):
    """A get/post that records its calls and gives the replies in turn."""
    calls = []

    def call(url, **kwargs):
        calls.append((url, kwargs))
        reply = replies[min(len(calls), len(replies)) - 1]
        if isinstance(reply, Exception):
            raise reply
        return reply
    call.calls = calls
    return call


class TelegramTest(unittest.TestCase):
    def test_a_token_names_its_bot(self):
        get = answers(Answer({"ok": True, "result": {"id": 1, "username": "my_dailies_bot"}}))
        self.assertEqual(C.telegram_bot(TG_TOKEN, get), "my_dailies_bot")
        self.assertTrue(get.calls[0][0].endswith(f"/bot{TG_TOKEN}/getMe"))

    def test_what_is_wrong_with_a_token(self):
        for bad in ("", "hello", "123456789:short", TG_TOKEN + " x"):
            with self.assertRaises(C.Refused) as e:
                C.telegram_bot(bad, answers(Answer({"ok": True})))   # not even asked
            self.assertEqual(str(e.exception), "connect.tg_token_shape")
        with self.assertRaises(C.Refused) as e:
            C.telegram_bot(TG_TOKEN, answers(Answer({"ok": False, "description": "Unauthorized"}, ok=False)))
        self.assertEqual(str(e.exception), "connect.tg_token_refused")
        with self.assertRaises(C.Refused) as e:
            C.telegram_bot(TG_TOKEN, answers(requests.exceptions.ConnectionError()))
        self.assertEqual(str(e.exception), "connect.no_network")

    def test_the_chat_is_whoever_wrote_last(self):
        nobody = answers(Answer({"ok": True, "result": []}))
        self.assertEqual(C.telegram_chat(TG_TOKEN, nobody), (None, ""))
        wrote = answers(Answer({"ok": True, "result": [
            {"message": {"chat": {"id": 111, "first_name": "Old"}}},
            {"message": {"chat": {"id": 222, "first_name": "Lvin"}}}]}))
        self.assertEqual(C.telegram_chat(TG_TOKEN, wrote), ("222", "Lvin"))
        # a refusal or no network while waiting is just "not yet"
        self.assertEqual(C.telegram_chat(TG_TOKEN, answers(Answer({"ok": False}))), (None, ""))
        self.assertEqual(C.telegram_chat(TG_TOKEN, answers(requests.exceptions.Timeout())), (None, ""))

    def test_send(self):
        post = answers(Answer({"ok": True}))
        self.assertTrue(C.telegram_send(TG_TOKEN, "222", "hi", post))
        self.assertEqual(post.calls[0][1]["json"], {"chat_id": "222", "text": "hi"})
        self.assertFalse(C.telegram_send(TG_TOKEN, "222", "hi", answers(Answer({}, ok=False))))
        self.assertFalse(C.telegram_send(TG_TOKEN, "222", "hi", answers(requests.exceptions.ConnectionError())))


class DiscordTest(unittest.TestCase):
    def test_a_webhook_names_its_channel(self):
        get = answers(Answer({"id": "1234567890123456789", "name": "Gachashift", "channel_id": "998877665544332211",
                              "guild_id": "1"}))
        self.assertEqual(C.discord_webhook("  " + WEBHOOK + " ", get),
                         {"name": "Gachashift", "channel_id": "998877665544332211"})
        self.assertEqual(get.calls[0][0], WEBHOOK)
        for url in ("https://discordapp.com/api/webhooks/1/a", "https://ptb.discord.com/api/v10/webhooks/1/a-b_c"):
            self.assertEqual(C.discord_webhook(url, get)["name"], "Gachashift")

    def test_what_is_wrong_with_a_webhook(self):
        for bad in ("", "https://discord.com/channels/1/2", "https://example.com/api/webhooks/1/abc",
                    "http://discord.com/api/webhooks/1/abc", "https://discord.com/api/webhooks/1"):
            with self.assertRaises(C.Refused) as e:
                C.discord_webhook(bad, answers(Answer({"id": "1"})))   # never sent anywhere else
            self.assertEqual(str(e.exception), "connect.dc_webhook_shape")
        with self.assertRaises(C.Refused) as e:
            C.discord_webhook(WEBHOOK, answers(Answer({"message": "Unknown Webhook", "code": 10015}, ok=False)))
        self.assertEqual(str(e.exception), "connect.dc_webhook_refused")
        with self.assertRaises(C.Refused) as e:
            C.discord_webhook(WEBHOOK, answers(requests.exceptions.ConnectionError()))
        self.assertEqual(str(e.exception), "connect.no_network")

    def test_a_bot_token_says_who_it_is_and_whether_it_reads_messages(self):
        app = {"id": "42", "name": "My App", "bot": {"username": "dailies"}, "flags": 1 << 19}
        get = answers(Answer(app))
        self.assertEqual(C.discord_bot(DC_TOKEN, get), {"id": "42", "name": "dailies", "reads_messages": True})
        self.assertEqual(get.calls[0][1]["headers"]["Authorization"], f"Bot {DC_TOKEN}")
        self.assertTrue(get.calls[0][0].endswith("/applications/@me"))
        for flags, reads in ((0, False), (None, False), (1 << 23, False), (1 << 18, True), ((1 << 19) | 64, True)):
            self.assertEqual(C.discord_bot(DC_TOKEN, answers(Answer(dict(app, flags=flags))))["reads_messages"], reads)
        self.assertEqual(C.discord_bot(DC_TOKEN, answers(Answer({"id": "42", "name": "My App"})))["name"], "My App")

    def test_what_is_wrong_with_a_bot_token(self):
        with self.assertRaises(C.Refused) as e:
            C.discord_bot("short", answers(Answer({"id": "1"})))
        self.assertEqual(str(e.exception), "connect.dc_token_shape")
        with self.assertRaises(C.Refused) as e:
            C.discord_bot(DC_TOKEN, answers(Answer({"message": "401: Unauthorized"}, ok=False)))
        self.assertEqual(str(e.exception), "connect.dc_token_refused")

    def test_the_invite_asks_for_just_what_the_commands_need(self):
        self.assertEqual(C.discord_invite("42"),
                         "https://discord.com/oauth2/authorize?client_id=42&scope=bot&permissions=101376")

    def test_seeing_and_saying(self):
        self.assertTrue(C.discord_sees(DC_TOKEN, "998877665544332211", answers(Answer({"id": "1"}))))
        self.assertFalse(C.discord_sees(DC_TOKEN, "998877665544332211", answers(Answer({"code": 50001}, ok=False))))
        self.assertFalse(C.discord_sees(DC_TOKEN, "general", answers(Answer({"id": "1"}))))   # a name isn't an ID
        self.assertFalse(C.discord_sees(DC_TOKEN, "", answers(Answer({"id": "1"}))))
        post = answers(Answer({"id": "1"}))
        self.assertTrue(C.discord_say(DC_TOKEN, "998877665544332211", "hi", post))
        self.assertTrue(post.calls[0][0].endswith("/channels/998877665544332211/messages"))
        self.assertEqual(post.calls[0][1]["json"], {"content": "hi"})


if __name__ == "__main__":
    unittest.main()
