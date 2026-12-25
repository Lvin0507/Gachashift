"""General: languages, what happens while running, and Telegram."""

import copy

import requests
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QGridLayout, QHBoxLayout, QLineEdit, QSlider, QSpinBox,
                               QVBoxLayout, QWidget)

from ..busy import DEFAULTS as BUSY_DEFAULTS
from ..config import save_config
from ..report import CARD_OK
from ..system import dim_gamma, restore_gamma
from ..winutil import allow_darker, darker_allowed

from .widgets import Choice, Toggle, button, label, panel

LANGUAGES = [("en", "English"), ("zh", "中文")]


def switch_row(text, checked, on_toggle, indent=0):
    row = QHBoxLayout()
    if indent:
        row.addSpacing(indent)   # a sub-option of the switch above
    row.text = label(text)
    row.addWidget(row.text, 1)
    toggle = Toggle(checked)
    toggle.toggled.connect(on_toggle)
    row.addWidget(toggle)
    row.toggle = toggle
    return row


SUB_INDENT = 28


def dim_controls(app, options):
    """Brightness slider, a 5-second preview, and (when Windows caps it) Allow darker."""
    holder = QWidget()
    col = QVBoxLayout(holder)
    col.setContentsMargins(0, 4, 0, 4)
    col.setSpacing(8)
    title = label(app.tr("general.dim_level", n=options.get("dim_level", 30)), "muted")
    col.addWidget(title)
    slider = QSlider(Qt.Horizontal)
    slider.setRange(1, 100)
    slider.setValue(int(options.get("dim_level", 30)))

    def set_level(v):
        title.setText(app.tr("general.dim_level", n=v))
        app.set_option("dim_level", v)

    slider.valueChanged.connect(set_level)
    col.addWidget(slider)

    row = QHBoxLayout()
    preview = button(app.tr("general.preview"))
    unlock = button(app.tr("general.unlock"))
    unlock.setToolTip(app.tr("general.unlock_hint"))
    unlock.setVisible(False)
    row.addWidget(preview)
    row.addWidget(unlock)
    row.addStretch()
    col.addLayout(row)
    result = label("", "hint", wrap=True)
    col.addWidget(result)

    state = {"left": 0, "brightness": None, "reached": None}
    timer = QTimer(holder)

    def finish():
        timer.stop()
        try:
            restore_gamma()
        except Exception:
            pass
        if state["brightness"] is not None:
            try:
                import screen_brightness_control as sbc
                for index, level in enumerate(state["brightness"]):
                    sbc.set_brightness(level, display=index)
            except Exception:
                pass
        preview.setEnabled(True)
        wanted = slider.value() / 100
        reached = state["reached"]
        if reached is None:
            result.setText(app.tr("general.preview_refused"))
        elif reached > wanted + 0.001:
            result.setText(app.tr("general.preview_capped", n=int(reached * 100)))
            unlock.setVisible(not darker_allowed())
        else:
            result.setText(app.tr("general.preview_ok"))

    def tick():
        state["left"] -= 1
        if state["left"] <= 0:
            finish()
        else:
            result.setText(app.tr("general.preview_on", n=state["left"]))

    def start():
        level = slider.value() / 100
        preview.setEnabled(False)
        try:
            import screen_brightness_control as sbc
            state["brightness"] = sbc.get_brightness()
            sbc.set_brightness(int(level * 100))
        except Exception:
            state["brightness"] = None
        try:
            state["reached"] = dim_gamma(level)
        except Exception:
            state["reached"] = None
        state["left"] = 6
        tick()
        timer.start(1000)

    def do_unlock():
        ok = allow_darker()
        result.setText(app.tr("general.unlock_done" if ok else "general.unlock_failed"))
        unlock.setVisible(not ok)

    timer.timeout.connect(tick)
    preview.clicked.connect(start)
    unlock.clicked.connect(do_unlock)
    return holder


def number_row(app, text, key, low, high):
    """A setting that is a number, saved as it is changed."""
    row = QHBoxLayout()
    row.addWidget(label(text, "muted"), 1)
    box = QSpinBox()
    box.setRange(low, high)
    box.setValue(int(app.cfg["options"].get(key, BUSY_DEFAULTS[key])))
    box.setFixedWidth(90)
    box.valueChanged.connect(lambda v: app.set_option(key, v))
    row.addWidget(box)
    return row


def choice_row(app, text, key, values):
    row = QHBoxLayout()
    row.addWidget(label(text, "muted"), 1)
    choice = Choice([(v, app.tr(f"general.busy_do_{v}")) for v in values],
                    app.cfg["options"].get(key, BUSY_DEFAULTS[key]))
    choice.changed.connect(lambda v: app.set_option(key, v))
    row.addWidget(choice)
    return row


def busy_card(app):
    """When someone is using the PC at the scheduled time (busy.py)."""
    options = app.cfg["options"]
    card, inner = panel(spacing=10)

    def opt(key):
        return bool(options.get(key, BUSY_DEFAULTS[key]))

    inner.addLayout(switch_row(app.tr("general.busy_check"), opt("busy_check"),
                               lambda on: (app.set_option("busy_check", on), details.setVisible(on))))
    inner.addWidget(label(app.tr("general.busy_hint"), "hint", wrap=True))
    details = QWidget()
    col = QVBoxLayout(details)
    col.setContentsMargins(0, 4, 0, 0)
    col.setSpacing(8)
    col.addWidget(label(app.tr("general.busy_signals"), "muted"))
    col.addLayout(number_row(app, app.tr("general.busy_input"), "busy_input_minutes", 0, 60))
    for key in ("busy_fullscreen", "busy_sound"):
        col.addLayout(switch_row(app.tr(f"general.{key}"), opt(key),
                                 lambda on, key=key: app.set_option(key, on)))
    col.addLayout(number_row(app, app.tr("general.busy_countdown"), "busy_countdown", 10, 600))
    col.addLayout(choice_row(app, app.tr("general.busy_no_answer"), "busy_no_answer",
                             ("later", "start", "skip")))
    col.addLayout(number_row(app, app.tr("general.busy_every"), "busy_every", 1, 120))
    col.addLayout(number_row(app, app.tr("general.busy_latest"), "busy_latest_hours", 0, 12))
    col.addLayout(choice_row(app, app.tr("general.busy_at_latest"), "busy_at_latest",
                             ("ask", "start", "skip")))
    col.addLayout(switch_row(app.tr("general.busy_notify"), opt("busy_notify"),
                             lambda on: app.set_option("busy_notify", on)))
    # into the card first: shown before it has a parent, it would flash up as a window of its own
    inner.addWidget(details)
    details.setVisible(opt("busy_check"))
    return card


def sections(app):
    """The settings' cards, by category: general, running, busy, telegram, discord. Built
    together, because some follow switches in another category (the phone report's switches
    follow Telegram and Discord)."""
    found = {}   # category: [cards], in the order the Settings page lists them

    # languages
    card, inner = panel(spacing=12)
    grid = QGridLayout()
    grid.setHorizontalSpacing(16)
    grid.setVerticalSpacing(10)
    for row, key in enumerate(("language", "report_language")):
        grid.addWidget(label(app.tr(f"general.{key}"), "h2"), row, 0)
        choice = Choice(LANGUAGES, app.cfg.get(key, "en"))
        choice.changed.connect(lambda value, key=key: app.set_language(key, value))
        grid.addWidget(choice, row, 1)
    grid.setColumnStretch(2, 1)
    inner.addLayout(grid)
    found["general"] = [card]

    # while running
    card, inner = panel(spacing=12)
    options = app.cfg["options"]
    phone_only = []   # widgets that do nothing without Telegram or Discord

    def follow_switch(toggle, widgets, also=lambda: True):
        """Grey these out while the switch above them is off (or `also` says no)."""
        def follow(*_):
            for widget in widgets:
                widget.setEnabled(toggle.isChecked() and also())
        toggle.toggled.connect(follow)
        follow()
        return follow

    for key, text in (("mute", "general.mute"), ("dim_screen", "general.dim"),
                      ("shutdown", "general.shutdown"), ("screenshots", "general.screenshots"),
                      ("overlay", "general.overlay")):
        row = switch_row(app.tr(text), bool(options.get(key, True)),
                         lambda on, key=key: app.set_option(key, on))
        inner.addLayout(row)
        if key == "dim_screen":
            inner.addWidget(label(app.tr("general.dim_hint"), "hint", wrap=True))
            dim = dim_controls(app, options)
            inner.addWidget(dim)
            follow_switch(row.toggle, [dim])   # the brightness only matters while dimming
        if key == "shutdown":
            # the other choice for when the PC stays on: off, but with the screen dark
            off_row = switch_row(app.tr("general.screen_off"), bool(options.get("screen_off_after", False)),
                                 lambda on: app.set_option("screen_off_after", on), indent=SUB_INDENT)
            inner.addLayout(off_row)
            off_hint = label(app.tr("general.screen_off_hint"), "hint", wrap=True)
            off_hint.setContentsMargins(SUB_INDENT, 0, 0, 0)
            inner.addWidget(off_hint)
            shut = row.toggle

            def follow_shutdown(*_, shut=shut, widgets=(off_row.toggle, off_row.text, off_hint)):
                for widget in widgets:   # only counts while shutting down is off
                    widget.setEnabled(not shut.isChecked())
            shut.toggled.connect(follow_shutdown)
            follow_shutdown()
        if key == "screenshots":
            inner.addWidget(label(app.tr("general.screenshots_hint"), "hint", wrap=True))
        if key == "overlay":
            inner.addWidget(label(app.tr("general.overlay_hint"), "hint", wrap=True))

    # what is sent to the phone: nothing to send it to without Telegram or Discord
    needs_phone = label(app.tr("general.needs_phone"), "hint", wrap=True)
    inner.addWidget(needs_phone)
    for key, text, hint in (("report_every_task", "general.every_task", "general.every_task_hint"),
                            ("game_news", "general.game_news", "general.game_news_hint"),
                            ("live_message", "general.live", "general.live_hint")):
        row = switch_row(app.tr(text), bool(options.get(key, key != "report_every_task")),
                         lambda on, key=key: app.set_option(key, on))
        inner.addLayout(row)
        hint_label = label(app.tr(hint), "hint", wrap=True)
        inner.addWidget(hint_label)
        phone_only += [row.toggle, row.text, hint_label]
        if key == "report_every_task":
            # only the short report folds tasks away; with every task listed it has no effect
            sub_row = switch_row(app.tr("general.progress"), bool(options.get("report_progress", True)),
                                 lambda on: app.set_option("report_progress", on), indent=SUB_INDENT)
            inner.addLayout(sub_row)
            sub_hint = label(app.tr("general.progress_hint"), "hint", wrap=True)
            sub_hint.setContentsMargins(SUB_INDENT, 0, 0, 0)
            inner.addWidget(sub_hint)
            every = row.toggle
            progress_widgets = [sub_row.toggle, sub_row.text, sub_hint]

    def phone_set():
        return bool(app.cfg["telegram"].get("enabled") or app.cfg.get("discord", {}).get("enabled"))

    def refresh_phone():
        on = phone_set()
        needs_phone.setVisible(not on)
        for widget in phone_only:
            widget.setEnabled(on)
        for widget in progress_widgets:
            widget.setEnabled(on and not every.isChecked())

    every.toggled.connect(lambda *_: refresh_phone())
    refresh_phone()
    inner.addLayout(switch_row(app.tr("general.update_games"), bool(options.get("update_games", False)),
                               lambda on: app.set_option("update_games", on)))
    inner.addWidget(label(app.tr("general.update_games_hint"), "hint", wrap=True))
    found["running"] = [card]

    found["busy"] = [busy_card(app)]

    # updates
    card, inner = panel(spacing=12)
    inner.addLayout(switch_row(app.tr("general.updates"), bool(options.get("check_updates", True)),
                               lambda on: app.set_option("check_updates", on)))
    inner.addLayout(switch_row(app.tr("general.known"), bool(options.get("known_issues", True)),
                               app.set_known_issues))
    inner.addWidget(label(app.tr("general.known_hint"), "hint", wrap=True))
    found["general"].append(card)

    # Telegram
    tg = app.cfg["telegram"]
    card, inner = panel(spacing=12)

    def set_enabled(on):
        tg["enabled"] = on
        app.changed()
        refresh_phone()

    head = switch_row(app.tr("general.telegram"), bool(tg.get("enabled")), set_enabled)
    head.itemAt(0).widget().setObjectName("h2")
    inner.addLayout(head)
    inner.addWidget(label(app.tr("general.telegram_hint"), "hint", wrap=True))

    grid = QGridLayout()
    grid.setHorizontalSpacing(12)
    grid.setVerticalSpacing(8)
    token = QLineEdit(tg.get("bot_token", ""))
    token.setEchoMode(QLineEdit.Password)
    chat = QLineEdit(tg.get("chat_id", ""))
    show = QCheckBox(app.tr("general.show"))
    show.toggled.connect(lambda on: token.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
    grid.addWidget(label(app.tr("general.bot_token"), "muted"), 0, 0)
    grid.addWidget(token, 0, 1)
    grid.addWidget(show, 0, 2)
    grid.addWidget(label(app.tr("general.chat_id"), "muted"), 1, 0)
    grid.addWidget(chat, 1, 1)
    grid.setColumnStretch(1, 1)
    inner.addLayout(grid)

    for edit, key in ((token, "bot_token"), (chat, "chat_id")):
        edit.textChanged.connect(lambda text, key=key: (tg.__setitem__(key, text.strip()), app.changed()))

    def set_remote(on):
        # the listener reads the saved settings, so they are saved with the switch
        tg["remote"] = on
        app.saved_cfg["telegram"] = copy.deepcopy(tg)
        save_config(app.saved_cfg)
        app.changed()
        from .. import remote
        # one listener answers both: it stops only when neither switch is on
        if remote.remote_on(app.saved_cfg):
            remote.turn_on()
        else:
            remote.turn_off()

    remote_row = switch_row(app.tr("general.remote"), bool(tg.get("remote")), set_remote)
    inner.addLayout(remote_row)
    remote_hint = label(app.tr("general.remote_hint"), "hint", wrap=True)
    inner.addWidget(remote_hint)
    from ..remote import command_list
    commands = label(command_list(app.lang), "hint", wrap=True)
    commands.setTextInteractionFlags(Qt.TextSelectableByMouse)
    inner.addWidget(commands)
    # the listener only answers Telegram while Telegram is on (remote.telegram_remote)
    follow_switch(head.toggle, [remote_row.toggle, remote_row.text, remote_hint, commands])

    result = label("", "muted", wrap=True)

    def send_test():
        if not tg.get("bot_token") or not tg.get("chat_id"):
            result.setText(app.tr("telegram.incomplete"))
            return
        try:
            r = requests.post(f"https://api.telegram.org/bot{tg['bot_token']}/sendMessage",
                              json={"chat_id": tg["chat_id"], "text": app.tr("telegram.test_text")},
                              timeout=15)
            ok = r.ok
        except requests.exceptions.RequestException:
            ok = False
        result.setText(app.tr("telegram.sent" if ok else "telegram.failed"))
        result.setObjectName("ok" if ok else "error")
        result.style().unpolish(result)
        result.style().polish(result)

    def find_chat():
        from ..remote import find_chat_id
        if not tg.get("bot_token"):
            result.setText(app.tr("telegram.incomplete"))
            return
        try:
            found, name = find_chat_id(tg["bot_token"])
        except (requests.exceptions.RequestException, ValueError) as e:
            found, name = None, ""
            result.setText(app.tr("telegram.bad_token", error=str(e)[:80]))
        else:
            result.setText(app.tr("telegram.found_chat", name=name or found) if found
                           else app.tr("telegram.no_chat"))
        if found:
            chat.setText(found)   # saved through the field's own textChanged
        result.setObjectName("ok" if found else "error")
        result.style().unpolish(result)
        result.style().polish(result)

    row = QHBoxLayout()
    row.addWidget(button(app.tr("general.find_chat"), None, find_chat))
    row.addWidget(button(app.tr("general.test_telegram"), None, send_test))
    row.addWidget(result, 1)
    inner.addLayout(row)
    from . import connect   # the step-by-step guides sit above the plain fields
    found["telegram"] = [connect.telegram_guide(app), card]
    found["discord"] = [connect.discord_guide(app), discord_card(app, refresh_phone)]
    return found



def discord_card(app, on_enabled=lambda: None):
    dc = app.cfg.setdefault("discord", {"enabled": False, "webhook_url": ""})
    card, inner = panel(spacing=12)

    def set_enabled(on):
        dc["enabled"] = on
        app.changed()
        on_enabled()

    head = switch_row(app.tr("general.discord"), bool(dc.get("enabled")), set_enabled)
    head.itemAt(0).widget().setObjectName("h2")
    inner.addLayout(head)
    inner.addWidget(label(app.tr("general.webhook_hint"), "hint", wrap=True))

    row = QHBoxLayout()
    row.addWidget(label(app.tr("general.webhook"), "muted"))
    url = QLineEdit(dc.get("webhook_url", ""))
    url.setEchoMode(QLineEdit.Password)  # the link itself is the password
    url.textChanged.connect(lambda text: (dc.__setitem__("webhook_url", text.strip()), app.changed()))
    row.addWidget(url, 1)
    show = QCheckBox(app.tr("general.show"))
    show.toggled.connect(lambda on: url.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
    row.addWidget(show)
    inner.addLayout(row)

    result = label("", "muted", wrap=True)

    def send_test():
        if not dc.get("webhook_url"):
            result.setText(app.tr("discord.incomplete"))
            return
        try:
            # the same kind of card the report arrives in, so the test shows what to expect
            ok = requests.post(dc["webhook_url"], json={"embeds": [{
                "title": "Gachashift", "description": app.tr("telegram.test_text"), "color": CARD_OK}]},
                               timeout=15).ok
        except requests.exceptions.RequestException:
            ok = False
        result.setText(app.tr("discord.sent" if ok else "discord.failed"))
        result.setObjectName("ok" if ok else "error")
        result.style().unpolish(result)
        result.style().polish(result)

    row = QHBoxLayout()
    row.addWidget(button(app.tr("general.test_telegram"), None, send_test))
    row.addWidget(result, 1)
    inner.addLayout(row)
    remote_widgets = discord_remote(app, dc, inner)

    def follow(on):
        for widget in remote_widgets:
            widget.setEnabled(on)
    head.toggle.toggled.connect(follow)
    follow(bool(dc.get("enabled")))
    return card


def discord_remote(app, dc, inner):
    """A bot of the player's own that answers the same commands as Telegram's."""
    grid = QGridLayout()
    grid.setHorizontalSpacing(12)
    grid.setVerticalSpacing(8)
    token = QLineEdit(dc.get("bot_token", ""))
    token.setEchoMode(QLineEdit.Password)
    channel = QLineEdit(dc.get("channel_id", ""))
    show = QCheckBox(app.tr("general.show"))
    show.toggled.connect(lambda on: token.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
    grid.addWidget(label(app.tr("general.discord_bot_token"), "muted"), 0, 0)
    grid.addWidget(token, 0, 1)
    grid.addWidget(show, 0, 2)
    grid.addWidget(label(app.tr("general.discord_channel"), "muted"), 1, 0)
    grid.addWidget(channel, 1, 1)
    grid.setColumnStretch(1, 1)
    for edit, key in ((token, "bot_token"), (channel, "channel_id")):
        edit.textChanged.connect(lambda text, key=key: (dc.__setitem__(key, text.strip()), app.changed()))

    def set_remote(on):
        # the listener reads the saved settings, so they are saved with the switch
        dc["remote"] = on
        app.saved_cfg["discord"] = copy.deepcopy(dc)
        save_config(app.saved_cfg)
        app.changed()
        from .. import remote
        if remote.remote_on(app.saved_cfg):
            remote.turn_on()
        else:
            remote.turn_off()

    remote_row = switch_row(app.tr("general.discord_remote"), bool(dc.get("remote")), set_remote)
    inner.addLayout(remote_row)
    grid_box = QWidget()
    grid_box.setLayout(grid)
    grid.setContentsMargins(0, 0, 0, 0)
    inner.addWidget(grid_box)
    remote_hint = label(app.tr("general.discord_remote_hint"), "hint", wrap=True)
    inner.addWidget(remote_hint)
    from ..remote import command_list
    commands = label(command_list(app.lang, "!"), "hint", wrap=True)
    commands.setTextInteractionFlags(Qt.TextSelectableByMouse)
    inner.addWidget(commands)
    return [remote_row.toggle, remote_row.text, grid_box, remote_hint, commands]
