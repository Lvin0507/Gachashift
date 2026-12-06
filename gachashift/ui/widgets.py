"""Small building blocks used across the pages."""

import os

from PySide6.QtCore import (Property, QEasingCurve, QEvent, QObject, QPropertyAnimation, QRectF, QSize, Qt,
                            QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QAbstractButton, QApplication, QButtonGroup, QFileDialog, QFrame,
                               QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QScrollArea, QVBoxLayout, QWidget)

from . import theme


def label(text, name=None, wrap=False):
    widget = QLabel(text)
    if name:
        widget.setObjectName(name)
    widget.setWordWrap(wrap)
    return widget


def button(text, name=None, on_click=None):
    widget = QPushButton(text)
    if name:
        widget.setObjectName(name)
    widget.setCursor(Qt.PointingHandCursor)
    if on_click:
        widget.clicked.connect(on_click)
    return widget


def panel(name="panel", margins=(20, 16, 20, 16), spacing=10):
    frame = QFrame()
    frame.setObjectName(name)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    return frame, layout


class Fold(QFrame):
    """A panel that shows one line (a title and where things stand) until it is clicked, then
    its contents below. The contents are only built the first time it opens."""

    OPEN_MS = 180
    flipped = Signal(bool)

    def __init__(self, title, summary="", kind="hint", fill=None, opened=False):
        super().__init__()
        self.setObjectName("panel")
        self.fill, self.filled, self.opened = fill, False, False
        col = QVBoxLayout(self)
        col.setContentsMargins(20, 12, 20, 12)
        col.setSpacing(0)
        self.head = QPushButton()
        self.head.setObjectName("fold")
        self.head.setCursor(Qt.PointingHandCursor)
        row = QHBoxLayout(self.head)
        row.setContentsMargins(0, 4, 0, 4)
        row.setSpacing(10)
        self.arrow = label("▸", "muted")
        self.arrow.setFixedWidth(14)
        row.addWidget(self.arrow)
        row.addWidget(label(title, "h2"))
        row.addStretch()
        self.summary = label(summary, kind)
        row.addWidget(self.summary)
        self.head.setMinimumHeight(self.head.layout().sizeHint().height())
        self.head.clicked.connect(lambda: self.set_open(not self.opened))
        col.addWidget(self.head)
        self.holder = QWidget()
        self.body = QVBoxLayout(self.holder)
        self.body.setContentsMargins(0, 10, 0, 6)
        self.body.setSpacing(10)
        self.holder.hide()
        col.addWidget(self.holder)
        self._grow = QPropertyAnimation(self.holder, b"maximumHeight", self)
        self._grow.setDuration(self.OPEN_MS)
        self._grow.setEasingCurve(QEasingCurve.OutCubic)
        self._grow.finished.connect(self._settled)
        if opened:
            self.set_open(True, animate=False)

    def set_summary(self, text, kind=None):
        self.summary.setText(text)
        if kind:
            self.summary.setObjectName(kind)
            restyle(self.summary)

    def set_open(self, on, animate=True):
        if on and not self.filled and self.fill:
            self.fill(self.body)
            self.filled = True
        self.opened = on
        self.arrow.setText("▾" if on else "▸")
        self._grow.stop()
        if not animate:
            self.holder.setMaximumHeight(16777215)
            self.holder.setVisible(on)
        else:
            self.holder.show()
            full = self.holder.sizeHint().height()
            self._grow.setStartValue(self.holder.height() if not on else 0)
            self._grow.setEndValue(full if on else 0)
            if on:
                self.holder.setMaximumHeight(0)
            self._grow.start()
        self.flipped.emit(on)

    def _settled(self):
        if self.opened:
            self.holder.setMaximumHeight(16777215)   # free to grow with its contents again
        else:
            self.holder.hide()


def shadowed(widget):
    """A soft dark shadow, for text that sits straight on the background image."""
    if theme.LIGHT and not theme.current.background:
        return widget   # dark text on a light plain background needs no glow
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(14)
    effect.setOffset(0, 1)
    effect.setColor(QColor(0, 0, 0, 200))
    widget.setGraphicsEffect(effect)
    return widget


def restyle(widget):
    """Re-apply the stylesheet after changing a dynamic property such as error=true."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def mix(a, b, t):
    """Colour a, moved t of the way (0..1) to colour b."""
    a, b = QColor(a), QColor(b)
    return QColor(round(a.red() + (b.red() - a.red()) * t), round(a.green() + (b.green() - a.green()) * t),
                  round(a.blue() + (b.blue() - a.blue()) * t))


class Toggle(QAbstractButton):
    """An on/off switch in the accent colour; the knob slides and the colour fades."""

    SLIDE_MS = 170

    def __init__(self, checked=False):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(46, 26)
        self._offset = 1.0 if checked else 0.0   # 0 = off, 1 = on; animated between
        self._slide = QPropertyAnimation(self, b"offset", self)
        self._slide.setDuration(self.SLIDE_MS)
        self._slide.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._start_slide)

    def sizeHint(self):
        return QSize(46, 26)

    def _start_slide(self, on):
        self._slide.stop()
        self._slide.setStartValue(self._offset)
        self._slide.setEndValue(1.0 if on else 0.0)
        self._slide.start()

    def _get_offset(self):
        return self._offset

    def _set_offset(self, value):
        self._offset = value
        self.update()

    offset = Property(float, _get_offset, _set_offset)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        if not self.isEnabled():
            p.setOpacity(0.35)   # a sub-option whose main switch makes it moot
        p.setBrush(mix(theme.LINE, theme.current.accent, self._offset))
        p.drawRoundedRect(QRectF(0, 3, 46, 20), 10, 10)
        p.setBrush(QColor(theme.KNOB))
        p.drawEllipse(QRectF(3 + 22 * self._offset, 5, 16, 16))


class SmoothScroll(QScrollArea):
    """A scroll area whose mouse wheel glides instead of jumping."""

    GLIDE_MS = 220

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.viewport().setAutoFillBackground(False)
        self._target = None
        self._glide = QVariantAnimation(self)
        self._glide.setDuration(self.GLIDE_MS)
        self._glide.setEasingCurve(QEasingCurve.OutCubic)
        self._glide.valueChanged.connect(lambda v: self.verticalScrollBar().setValue(int(v)))
        self._glide.finished.connect(self._done)

    def _done(self):
        self._target = None

    def wheelEvent(self, event):
        bar = self.verticalScrollBar()
        steps = event.angleDelta().y() / 120
        if not steps or bar.maximum() == 0 or event.modifiers() != Qt.NoModifier:
            return super().wheelEvent(event)   # a touchpad's pixel scrolling, or zoom keys
        start = self._target if self._target is not None else bar.value()
        # Windows' own lines per notch, a little further, so a notch still covers a card
        distance = steps * QApplication.wheelScrollLines() * bar.singleStep() * 1.5
        self._target = max(bar.minimum(), min(bar.maximum(), round(start - distance)))
        self._glide.stop()
        self._glide.setStartValue(bar.value())
        self._glide.setEndValue(self._target)
        self._glide.start()
        event.accept()

    def keep_position(self):
        """The scroll position, to put back after the page inside is rebuilt."""
        return self.verticalScrollBar().value()


class SlideOver(QWidget):
    """A page change that moves: the new page's picture glides in and fades up, drawn on top
    of the area for a moment, then removed. dx/dy: -1, 0 or 1, the side it comes from
    (1 = from the right / from below; both 0 = just fades in)."""

    SLIDE_MS = 200

    def __init__(self, host, new, dx=0, dy=0, done=lambda: None):
        super().__init__(host.parentWidget())
        self.new, self.dx, self.dy, self.t = new, dx, dy, 0.0
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(host.geometry())
        self.show()
        self.raise_()
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(self.SLIDE_MS)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.valueChanged.connect(self._step)

        def finish():
            done()
            self.deleteLater()
        self.anim.finished.connect(finish)
        self.anim.start()

    def _step(self, value):
        self.t = value
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setOpacity(min(1.0, 0.25 + self.t))
        distance = 48 * (1 - self.t)   # a short glide reads as motion without dragging
        p.drawPixmap(round(self.dx * distance), round(self.dy * distance), self.new)


def slide_to(host, change, dx=0, dy=0, then=lambda: None):
    """Swap what `host` (a scroll area) shows by calling change(), the new content gliding in.
    then(): called once the new content is ready, as the motion starts, so a tab highlight
    can move with it instead of ahead of it."""
    running = getattr(host, "_sliding", None)
    if running is not None:
        running.anim.setCurrentTime(running.anim.duration())   # finish it now
    if not host.isVisible():
        change()
        then()
        return
    change()
    content = host.widget()
    if content is not None and content.layout() is not None:
        content.layout().activate()
    new = host.grab()
    if content is not None:
        content.setVisible(False)   # the overlay shows it until the slide ends

    def done():
        host._sliding = None
        try:
            if content is not None:
                content.setVisible(True)
        except RuntimeError:
            pass   # already replaced by a newer page
    host._sliding = SlideOver(host, new, dx, dy, done=done)
    then()


class Ripple(QWidget):
    """A soft circle spreading from where something was clicked, then gone."""

    def __init__(self, target, at):
        super().__init__(target)
        self.at, self.t = at, 0.0
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(target.rect())
        self.reach = max(target.width(), target.height()) * 1.1
        self.show()
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(380)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.valueChanged.connect(self._step)
        self.anim.finished.connect(self.deleteLater)
        self.anim.start()

    def _step(self, value):
        self.t = value
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        clip = QPainterPath()
        radius = min(14.0, self.height() / 2)
        clip.addRoundedRect(QRectF(self.rect()), radius, radius)
        p.setClipPath(clip)
        p.setPen(Qt.NoPen)
        tint = QColor("#000000" if theme.LIGHT else "#FFFFFF")
        tint.setAlphaF(0.16 * (1 - self.t))
        p.setBrush(tint)
        r = 8 + self.reach * self.t
        p.drawEllipse(QRectF(self.at.x() - r, self.at.y() - r, 2 * r, 2 * r))


class ClickRipples(QObject):
    """Installed on the application: every button, and anything marked ripple=True, answers a
    click with a ripple."""

    def eventFilter(self, obj, event):
        if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton \
                and isinstance(obj, QWidget) and obj.isEnabled() \
                and ((isinstance(obj, QAbstractButton) and not isinstance(obj, Toggle))
                     or obj.property("ripple")):
            try:
                Ripple(obj, event.position())
            except RuntimeError:
                pass
        return False


def image_focus(value):
    """A saved focus point as two numbers from 0 to 1; the middle when there is none or it
    can't be read."""
    try:
        x, y = (min(1.0, max(0.0, float(v))) for v in value)
        return x, y
    except (TypeError, ValueError):
        return 0.5, 0.5


class ImageBox(QWidget):
    """An image cropped to fill a rounded rectangle, or a soft placeholder when there is none.
    focus is the point of the image kept in view when it is cropped: (0, 0) its top left,
    (0.5, 0.5) its middle."""

    def __init__(self, path="", width=56, height=56, radius=10, fixed=True, focus=None):
        super().__init__()
        self.radius = radius
        self.focus = image_focus(focus)
        self.pixmap = QPixmap()
        self.set_path(path)
        if fixed:
            self.setFixedSize(width, height)
        else:
            self.setFixedHeight(height)

    _loaded = {}   # (path, modified time) -> QPixmap: a page rebuilt doesn't read the file again

    def set_path(self, path):
        self.pixmap, self._fitted = QPixmap(), None
        if path and os.path.exists(path):
            key = (path, os.path.getmtime(path))
            if key not in ImageBox._loaded:
                if len(ImageBox._loaded) > 40:
                    ImageBox._loaded.clear()
                ImageBox._loaded[key] = QPixmap(path)
            self.pixmap = ImageBox._loaded[key]
        self.update()

    def has_image(self):
        return not self.pixmap.isNull()

    def overflow(self):
        """How far the image, scaled to fill, runs past the box across and down."""
        if self.pixmap.isNull() or self.pixmap.width() <= 0 or self.pixmap.height() <= 0:
            return 0, 0
        scale = max(self.width() / self.pixmap.width(), self.height() / self.pixmap.height())
        return (max(0, round(self.pixmap.width() * scale) - self.width()),
                max(0, round(self.pixmap.height() * scale) - self.height()))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        rect = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(rect, self.radius, self.radius)
        p.setClipPath(clip)
        if self.pixmap.isNull():
            p.fillRect(rect, QColor(theme.LINE))
            return
        if self._fitted is None or self._fitted[0] != self.size():
            self._fitted = (self.size(), self.pixmap.scaled(self.size(), Qt.KeepAspectRatioByExpanding,
                                                            Qt.SmoothTransformation))
        scaled = self._fitted[1]
        x = round(max(0, scaled.width() - self.width()) * self.focus[0])
        y = round(max(0, scaled.height() - self.height()) * self.focus[1])
        p.drawPixmap(0, 0, scaled, x, y, self.width(), self.height())


class Choice(QWidget):
    """A row of joined buttons where exactly one is selected (official / steam, asia / ...)."""

    changed = Signal(str)

    def __init__(self, options, current):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(1)
        self.group = QButtonGroup(self)
        for value, text in options:
            b = button(text, "seg")
            b.setCheckable(True)
            b.setChecked(value == current)
            b.clicked.connect(lambda _=False, v=value: self.changed.emit(v))
            self.group.addButton(b)
            row.addWidget(b)
        row.addStretch()
        buttons = self.group.buttons()
        if buttons:  # round only the outer corners
            buttons[0].setStyleSheet("border-top-left-radius: 8px; border-bottom-left-radius: 8px;")
            buttons[-1].setStyleSheet("border-top-right-radius: 8px; border-bottom-right-radius: 8px;")


class DayChips(QWidget):
    """Seven toggle chips, Monday first."""

    changed = Signal(list)

    def __init__(self, names, days):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.chips = []
        for index, name in enumerate(names):
            chip = button(name, "chip")
            chip.setCheckable(True)
            chip.setChecked(index in days)
            chip.toggled.connect(self.emit_days)
            self.chips.append(chip)
            row.addWidget(chip)
        row.addStretch()

    def emit_days(self):
        self.changed.emit([i for i, chip in enumerate(self.chips) if chip.isChecked()])


class Field(QWidget):
    """Label, one-line hint, input box with an optional side button, and an error line."""

    def __init__(self, title, hint, value, side_text=None, on_side=None):
        super().__init__()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(4)
        box.addWidget(label(title, "h2"))
        if hint:
            box.addWidget(label(hint, "hint", wrap=True))
        row = QHBoxLayout()
        row.setSpacing(8)
        self.edit = QLineEdit(value)
        row.addWidget(self.edit, 1)
        if side_text:
            row.addWidget(button(side_text, None, on_side))
        box.addLayout(row)
        self.error = label("", "error")
        self.error.hide()
        box.addWidget(self.error)

    def set_error(self, text):
        self.edit.setProperty("error", "true" if text else "false")
        restyle(self.edit)
        self.error.setText(text)
        self.error.setVisible(bool(text))


def pick_file(parent, kind, start=""):
    """A file or folder chosen by the user, or "" if they cancelled."""
    start = os.path.dirname(start) if start else ""
    if kind == "dir":
        path = QFileDialog.getExistingDirectory(parent, "", start)
    elif kind == "exe":
        path, _ = QFileDialog.getOpenFileName(parent, "", start, "Programs (*.exe)")
    elif kind == "program":
        path, _ = QFileDialog.getOpenFileName(parent, "", start,
                                              "Programs and scripts (*.exe *.bat *.cmd *.ps1 *.py)")
    elif kind == "image":
        path, _ = QFileDialog.getOpenFileName(parent, "", start, "Images (*.png *.jpg *.jpeg *.webp *.bmp)")
    else:
        path, _ = QFileDialog.getOpenFileName(parent, "", start)
    return os.path.normpath(path) if path else ""


class PillTabs(QWidget):
    """A row (or column) of choices with a highlight that glides to the one picked, like the
    tabs at the top of the window and the categories on the Settings page."""

    picked = Signal(str)
    GLIDE_MS = 240

    def __init__(self, items, current, vertical=False, name="tab"):
        super().__init__()
        box = QVBoxLayout(self) if vertical else QHBoxLayout(self)
        box.setContentsMargins(4, 4, 4, 4)
        box.setSpacing(4 if vertical else 2)
        self.buttons = {}
        group = QButtonGroup(self)
        for key, text in items:
            b = button(text, name, lambda _=False, k=key: self.picked.emit(k))
            b.setCheckable(True)
            group.addButton(b)
            box.addWidget(b)
            self.buttons[key] = b
        if vertical:
            box.addStretch()
        self.current = current
        self._pill = QRectF()
        self._glide = QVariantAnimation(self)
        self._glide.setDuration(self.GLIDE_MS)
        self._glide.setEasingCurve(QEasingCurve.OutCubic)
        self._glide.valueChanged.connect(self._move)
        if current in self.buttons:
            self.buttons[current].setChecked(True)

    def _move(self, rect):
        self._pill = QRectF(rect)
        self.update()

    def _target(self):
        b = self.buttons.get(self.current)
        return QRectF(b.geometry()) if b is not None else QRectF()

    def pick(self, key, animate=True):
        """Show `key` as the picked one (the page itself is changed by whoever listens)."""
        if key not in self.buttons:
            return
        self.buttons[key].setChecked(True)
        self.current = key
        target = self._target()
        if animate and self.isVisible() and not self._pill.isNull():
            self._glide.stop()
            self._glide.setStartValue(self._pill)
            self._glide.setEndValue(target)
            self._glide.start()
        else:
            self._move(target)

    def glide_from(self, key):
        """Once shown, slide the highlight over from `key` (the page was rebuilt for the new one)."""
        self._from = key

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._glide.state() != QVariantAnimation.Running:
            self._move(self._target())

    def showEvent(self, event):
        super().showEvent(event)
        start = self.buttons.get(getattr(self, "_from", None))
        self._from = None
        if start is not None:
            from PySide6.QtCore import QTimer
            # the buttons have their places only after this event
            QTimer.singleShot(0, lambda: self._glide_between(QRectF(start.geometry()), self._target()))
        else:
            self._move(self._target())

    def _glide_between(self, begin, end):
        self._pill = begin
        self._glide.stop()
        self._glide.setStartValue(begin)
        self._glide.setEndValue(end)
        self._glide.start()

    def paintEvent(self, _):
        if self._pill.isNull():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.PICKED))
        radius = min(self._pill.height() / 2, 10)
        p.drawRoundedRect(self._pill, radius, radius)


class ProgressBar(QWidget):
    """A thin bar for how far a game's day got (activity, commissions, daily training)."""

    def __init__(self, fraction, color):
        super().__init__()
        self.fraction, self.color = max(0.0, min(1.0, fraction)), color
        self.setFixedHeight(6)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.LINE))
        p.drawRoundedRect(QRectF(self.rect()), 3, 3)
        if self.fraction > 0:
            p.setBrush(QColor(self.color))
            p.drawRoundedRect(QRectF(0, 0, max(6.0, self.width() * self.fraction), self.height()), 3, 3)
