"""The "about to start" question for a scheduled run, shown only when someone is at the PC and
nothing is full screen (busy.py decides). Built with Qt like the app, so the packaged exe
doesn't need a second GUI toolkit.

It opens in the bottom-right corner without taking the focus, so someone typing or playing
in a window isn't pulled out of what they're doing; they can still click its buttons."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .i18n import t

BG, PANEL, TEXT, MUTED, ACCENT = "#141B2D", "#2D3858", "#E9E7F2", "#98A1BE", "#F4B860"
MARGIN = 16


def ask_before_start(lang, seconds=60, no_answer="later", later_minutes=15, latest=""):
    """"start", "later" or "skip" as chosen, or None when nobody answered in time.
    later_minutes None: no Later button (the latest time has come). no_answer only words the
    countdown ("Waiting 15 min in 42 s"); busy.py decides what no answer does."""
    app = QApplication.instance() or QApplication([])
    family = "Microsoft YaHei UI" if lang == "zh" else "Segoe UI"
    dialog = QDialog()
    dialog.setWindowTitle("Gachashift")
    dialog.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint
                          | Qt.WindowCloseButtonHint | Qt.WindowDoesNotAcceptFocus)
    dialog.setAttribute(Qt.WA_ShowWithoutActivating)
    dialog.setStyleSheet(f"""
        QDialog {{ background: {BG}; }}
        * {{ font-family: "{family}"; font-size: 14px; color: {TEXT}; }}
        QLabel#title {{ font-size: 18px; font-weight: 700; }}
        QLabel#text {{ color: {MUTED}; }}
        QPushButton {{ background: {PANEL}; border: none; border-radius: 8px; padding: 8px 18px; }}
        QPushButton#start {{ background: {ACCENT}; color: {BG}; font-weight: 700; }}
    """)
    col = QVBoxLayout(dialog)
    col.setContentsMargins(24, 20, 24, 20)
    col.setSpacing(12)
    title = QLabel(t(lang, "prompt.title"))
    title.setObjectName("title")
    text = QLabel()
    text.setObjectName("text")
    text.setWordWrap(True)
    text.setFixedWidth(400)
    col.addWidget(title)
    col.addWidget(text)
    row = QHBoxLayout()
    skip = QPushButton(t(lang, "prompt.skip"))
    row.addWidget(skip)
    later = None
    if later_minutes:
        later = QPushButton(t(lang, "prompt.later", n=later_minutes))
        row.addWidget(later)
    row.addStretch()
    start = QPushButton(t(lang, "prompt.start"))
    start.setObjectName("start")
    row.addWidget(start)
    col.addLayout(row)

    result = {"choice": None}
    left = {"n": seconds}
    then = {"start": "prompt.then_start", "later": "prompt.then_later", "skip": "prompt.then_skip"}

    def tick():
        left["n"] -= 1
        if left["n"] <= 0:
            dialog.done(0)
            return
        line = t(lang, "prompt.text") + " " + t(lang, then.get(no_answer, "prompt.then_start"),
                                                  n=left["n"], minutes=later_minutes or 0)
        if latest:
            line += " " + t(lang, "prompt.latest", latest=latest)
        text.setText(line)

    def choose(choice):
        result["choice"] = choice
        dialog.done(1)

    timer = QTimer(dialog)
    timer.timeout.connect(tick)
    skip.clicked.connect(lambda: choose("skip"))
    start.clicked.connect(lambda: choose("start"))
    if later is not None:
        later.clicked.connect(lambda: choose("later"))
    left["n"] += 1
    tick()
    dialog.adjustSize()
    area = app.primaryScreen().availableGeometry()
    dialog.move(area.x() + area.width() - dialog.width() - MARGIN,
                area.y() + area.height() - dialog.height() - MARGIN)
    timer.start(1000)
    dialog.exec()
    timer.stop()
    return result["choice"]
