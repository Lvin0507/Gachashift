"""Step-by-step guides for connecting Telegram and Discord, at the top of their Settings
pages. Each shows only the step to do next and lets the app find out what it can itself
(connect.py): which bot a token belongs to, the chat ID, a webhook's channel, the invite link.
The plain fields stay below for anyone who would rather fill them in by hand."""

import copy
import threading
import webbrowser

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QLineEdit

from .. import connect as C
from ..config import save_config
from ..report import CARD_OK
from .widgets import Toggle, button, label, panel, restyle


class Job(QObject):
    """One call to a service, made off the window's thread; `done` brings back its result."""
    done = Signal(object)


def background(owner, work, then):
    """Run work() in a thread and hand what it returns (or the Refused it raised) to then()."""
    job = Job(owner)
    job.done.connect(then)

    def run():
        try:
            result = work()
        except C.Refused as e:
            result = e
        except Exception as e:   # a guide must never take the app down
            print(f"connect: {type(e).__name__}: {e}")
            result = C.Refused("connect.no_network")
        try:
            job.done.emit(result)
        except RuntimeError:
            pass   # the page was left meanwhile
    threading.Thread(target=run, daemon=True).start()


def state_of(app):
    if not hasattr(app, "connect_state"):
        app.connect_state = {}   # what the guides learned this session (bot names, where they are)
    return app.connect_state


def save_remote(app, section, on):
    """The listener reads the saved settings, so a remote switch is saved at once."""
    app.cfg[section]["remote"] = on
    app.saved_cfg[section] = copy.deepcopy(app.cfg[section])
    save_config(app.saved_cfg)
    app.changed()
    from .. import remote
    if remote.remote_on(app.saved_cfg):
        remote.turn_on()
    else:
        remote.turn_off()


class Guide:
    """The card both guides are built from: a title, marks for the steps, and helpers for
    the rows a step is made of."""

    def __init__(self, app, section, title, steps, current):
        self.app, self.section = app, section
        self.card, self.box = panel("setup", spacing=10)
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(label(title, "h2"))
        head.addStretch()
        for i in range(steps):
            done = i < current
            mark = label("✓" if done else str(i + 1), "stepdone" if done else ("stepnow" if i == current else "steptodo"))
            mark.setFixedSize(26, 26)
            mark.setAlignment(Qt.AlignCenter)
            head.addWidget(mark)
        self.box.addLayout(head)
        self.said = label("", "hint", wrap=True)
        self.said.hide()

    def tr(self, key, **kwargs):
        return self.app.tr(key, **kwargs)

    def again(self):
        self.app.show_page("settings", self.section)

    def text(self, key, kind="muted", **kwargs):
        widget = label(self.tr(key, **kwargs), kind, wrap=True)
        self.box.addWidget(widget)
        return widget

    def title(self, key, **kwargs):
        self.box.addWidget(label(self.tr(key, **kwargs), "gamename"))

    def row(self, *widgets):
        row = QHBoxLayout()
        row.setSpacing(8)
        for widget in widgets:
            row.addWidget(widget, 1 if isinstance(widget, QLineEdit) else 0)
        if not any(isinstance(w, QLineEdit) for w in widgets):
            row.addStretch()
        self.box.addLayout(row)

    def secret(self, placeholder):
        edit = QLineEdit()
        edit.setEchoMode(QLineEdit.Password)
        edit.setPlaceholderText(self.tr(placeholder))
        return edit

    def link(self, key, url, primary=False, **kwargs):
        return button(self.tr(key, **kwargs), "primary" if primary else None, lambda: webbrowser.open(url))

    def say(self, key, kind="error", **kwargs):
        if self.said.parent() is None:
            self.box.addWidget(self.said)
        self.said.setObjectName(kind)
        restyle(self.said)
        self.said.setText(self.tr(key, **kwargs))
        self.said.show()

    def finish(self):
        if self.said.parent() is None:
            self.box.addWidget(self.said)
        return self.card

    def ask(self, work, then, busy=None):
        """Ask a service in the background; a Refused is shown, anything else goes to then()."""
        if busy is not None:
            busy.setEnabled(False)
        self.say("connect.checking", "hint")

        def answered(result):
            if busy is not None:
                busy.setEnabled(True)
            if isinstance(result, C.Refused):
                self.say(str(result))
            else:
                then(result)
        background(self.card, work, answered)


# --- Telegram -------------------------------------------------------------------------------

def telegram_guide(app):
    tg, state = app.cfg["telegram"], state_of(app)
    token, chat = tg.get("bot_token") or "", tg.get("chat_id") or ""
    step = 0 if (not token or state.get("tg_redo")) else (1 if not chat else 2)
    g = Guide(app, "telegram", app.tr("connect.tg_title"), 3, step if step < 2 else 3)

    if step == 0:
        g.title("connect.tg_step1")
        g.text("connect.tg_step1_how")
        edit = g.secret("connect.tg_token_here")
        go = button(g.tr("setup.next"), "primary")

        def check():
            new = edit.text().strip()

            def accepted(name):
                changed = new != token
                tg["bot_token"] = new
                if changed:
                    tg["chat_id"] = ""   # another bot: its chat is found again
                state.update(tg_name=name, tg_redo=False)
                app.changed()
                g.again()
            g.ask(lambda: C.telegram_bot(new), accepted, go)
        go.clicked.connect(check)
        edit.returnPressed.connect(check)
        g.row(g.link("connect.open_botfather", C.BOTFATHER), edit, go)
        if token:
            g.row(button(g.tr("connect.keep"), "link", lambda: (state.update(tg_redo=False), g.again())))
    elif step == 1:
        name = state.get("tg_name")
        g.title("connect.tg_step2")
        g.text("connect.tg_step2_how")
        open_chat = button(g.tr("connect.open_bot", name="@" + name if name else "bot"), "primary",
                           lambda: webbrowser.open(f"https://t.me/{state.get('tg_name') or ''}"))
        open_chat.setEnabled(bool(name))
        g.row(open_chat, button(g.tr("connect.other_token"), "link", lambda: (state.update(tg_redo=True), g.again())))
        g.say("connect.tg_waiting", "hint")
        looking = {"busy": False}

        def named(found):
            state["tg_name"] = found
            open_chat.setText(g.tr("connect.open_bot", name="@" + found))
            open_chat.setEnabled(True)

        def look():
            if looking["busy"]:
                return
            looking["busy"] = True

            def work():
                chat_id, who = C.telegram_chat(token)
                sent = bool(chat_id) and C.telegram_send(token, chat_id, app.tr("telegram.test_text"))
                return chat_id, who, sent

            def found(result):
                looking["busy"] = False
                if isinstance(result, C.Refused) or not result[0]:
                    return   # nobody has written yet: keep waiting
                timer.stop()
                tg["chat_id"], tg["enabled"] = result[0], True
                state["tg_sent"] = result[2]
                app.changed()
                g.again()
            background(g.card, work, found)

        if not name:
            background(g.card, lambda: C.telegram_bot(token), lambda r: isinstance(r, str) and named(r))
        timer = QTimer(g.card)   # stops with the card
        timer.timeout.connect(look)
        timer.start(2500)
    else:
        name = state.get("tg_name")
        g.text("connect.tg_done_named" if name else "connect.tg_done", "ok", name="@" + (name or ""))
        if "tg_sent" in state:
            g.text("telegram.sent" if state.pop("tg_sent") else "telegram.failed", "hint")
        toggle = Toggle(bool(tg.get("remote")) and bool(tg.get("enabled")))
        toggle.setEnabled(bool(tg.get("enabled")))

        def remote(on):
            save_remote(app, "telegram", on)
            app.rebuild_soon("settings")   # the switch in the card below follows
        toggle.toggled.connect(remote)
        row = QHBoxLayout()
        row.addWidget(label(g.tr("connect.tg_remote"), None), 1)
        row.addWidget(toggle)
        g.box.addLayout(row)
        g.text("connect.tg_remote_how", "hint")

        def test():
            g.ask(lambda: C.telegram_send(token, chat, app.tr("telegram.test_text")),
                  lambda ok: g.say("telegram.sent" if ok else "telegram.failed", "ok" if ok else "error"))
        g.row(button(g.tr("general.test_telegram"), None, test),
              button(g.tr("connect.redo"), "link", lambda: (state.update(tg_redo=True), g.again())))
    return g.finish()


# --- Discord --------------------------------------------------------------------------------

def discord_guide(app):
    dc, state = app.cfg.setdefault("discord", {"enabled": False, "webhook_url": ""}), state_of(app)
    url = dc.get("webhook_url") or ""
    step = 0 if (not url or state.get("dc_redo")) else 1
    g = Guide(app, "discord", app.tr("connect.dc_title"), 1, step)

    if step == 0:
        g.title("connect.dc_step1")
        g.text("connect.dc_step1_how")
        edit = g.secret("connect.dc_webhook_here")
        go = button(g.tr("setup.next"), "primary")

        def check():
            new = edit.text().strip()

            def work():
                info = C.discord_webhook(new)
                info["sent"] = C.discord_card(new, app.tr("telegram.test_text"), CARD_OK)
                return info

            def accepted(info):
                dc["webhook_url"], dc["enabled"] = new, True
                if info["channel_id"] and not dc.get("channel_id"):
                    dc["channel_id"] = info["channel_id"]   # commands are answered in the same channel
                state.update(dc_name=info["name"], dc_redo=False, dc_sent=info["sent"])
                app.changed()
                g.again()
            g.ask(work, accepted, go)
        go.clicked.connect(check)
        edit.returnPressed.connect(check)
        g.row(edit, go)
        if url:
            g.row(button(g.tr("connect.keep"), "link", lambda: (state.update(dc_redo=False), g.again())))
        return g.finish()

    name = state.get("dc_name")
    g.text("connect.dc_done_named" if name else "connect.dc_done", "ok", name=name or "")
    if "dc_sent" in state:
        g.text("discord.sent" if state.pop("dc_sent") else "discord.failed", "hint")

    def test():
        g.ask(lambda: C.discord_card(url, app.tr("telegram.test_text"), CARD_OK),
              lambda ok: g.say("discord.sent" if ok else "discord.failed", "ok" if ok else "error"))
    g.row(button(g.tr("general.test_telegram"), None, test),
          button(g.tr("connect.redo"), "link", lambda: (state.update(dc_redo=True), g.again())))
    discord_commands(app, g, dc, state)
    return g.finish()


def discord_commands(app, g, dc, state):
    """The optional second half: a bot of the player's own, so commands work in Discord too."""
    token, channel = dc.get("bot_token") or "", dc.get("channel_id") or ""
    g.box.addSpacing(6)
    g.title("connect.dc_remote")
    if dc.get("remote") and token and channel and not state.get("dcr_redo"):
        g.text("connect.dc_remote_done", "ok")
        toggle = Toggle(bool(dc.get("enabled")))
        toggle.setEnabled(bool(dc.get("enabled")))

        def remote(on):
            save_remote(app, "discord", on)
            app.rebuild_soon("settings")
        toggle.toggled.connect(remote)
        row = QHBoxLayout()
        row.addWidget(label(g.tr("general.discord_remote"), None), 1)
        row.addWidget(toggle)
        g.box.addLayout(row)
        g.row(button(g.tr("connect.redo"), "link", lambda: (state.update(dcr_redo=True, dcr_open=True), g.again())))
        return
    if not state.get("dcr_open"):
        g.text("connect.dc_remote_what")
        g.row(button(g.tr("connect.dc_remote_start"), None, lambda: (state.update(dcr_open=True), g.again())))
        return

    bot = state.get("dc_bot")
    if not token or state.get("dcr_redo") or bot is None:
        # 1: the bot and its token
        g.text("connect.dcr_step1")
        edit = g.secret("connect.dc_token_here")
        go = button(g.tr("setup.next"), "primary")

        def check():
            new = edit.text().strip() or token

            def accepted(info):
                dc["bot_token"] = new
                state.update(dc_bot=info, dcr_redo=False, dc_intent_sure=False)
                app.changed()
                g.again()
            g.ask(lambda: C.discord_bot(new), accepted, go)
        go.clicked.connect(check)
        edit.returnPressed.connect(check)
        g.row(g.link("connect.open_portal", C.DISCORD_PORTAL), edit, go)
        if token and not state.get("dcr_redo"):
            g.text("connect.dcr_have_token", "hint")
        return

    bot_page = f"{C.DISCORD_PORTAL}/{bot['id']}/bot"
    if not bot["reads_messages"] and not state.get("dc_intent_sure"):
        # 2: the one switch only the player can flip
        g.text("connect.dcr_step2", name=bot["name"])
        check = button(g.tr("connect.dcr_check"), "primary")

        def checked(info):
            state["dc_bot"] = info
            if info["reads_messages"]:
                g.again()
            else:
                g.say("connect.dcr_intent_off")
                sure.show()
        check.clicked.connect(lambda: g.ask(lambda: C.discord_bot(token), checked, check))
        sure = button(g.tr("connect.dcr_sure"), "link", lambda: (state.update(dc_intent_sure=True), g.again()))
        sure.hide()
        g.row(g.link("connect.open_bot_page", bot_page), check, sure)
        return

    # 3: into the server, and a check that it sees the channel
    g.text("connect.dcr_step3", name=bot["name"])
    edit = QLineEdit(channel)
    edit.setPlaceholderText(g.tr("general.discord_channel"))
    check = button(g.tr("connect.dcr_check"), "primary")

    def verify():
        where = edit.text().strip()

        def work():
            if not C.discord_sees(token, where):
                raise C.Refused("connect.dcr_not_in")
            return C.discord_say(token, where, app.tr("connect.dcr_hello"))

        def accepted(said):
            dc["channel_id"], dc["enabled"] = where, True
            save_remote(app, "discord", True)
            state.update(dcr_open=False, dcr_said=said)
            g.again()
        g.ask(work, accepted, check)
    check.clicked.connect(verify)
    g.row(g.link("connect.dcr_invite", C.discord_invite(bot["id"])), edit, check)
    g.text("connect.dcr_channel_how", "hint")
