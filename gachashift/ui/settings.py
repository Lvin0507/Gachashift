"""Settings: the categories down the left, one category's cards on the right. Picking a
category slides its cards in, from below for one further down the list, from above for one
further up."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from . import appearance, general
from .widgets import PillTabs, SmoothScroll, label, shadowed, slide_to

CATEGORIES = ["general", "running", "busy", "telegram", "discord", "appearance"]


def build(app):
    section = app.settings_section if app.settings_section in CATEGORIES else CATEGORIES[0]
    page = QWidget()
    row = QHBoxLayout(page)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(18)

    tabs = PillTabs([(key, app.tr(f"settings.{key}")) for key in CATEGORIES], section,
                    vertical=True, name="cat")
    tabs.setFixedWidth(170)
    tabs.setObjectName("catbar")
    tabs.setAttribute(Qt.WA_StyledBackground)   # the stylesheet's panel behind the list
    row.addWidget(tabs)

    right = QVBoxLayout()
    right.setContentsMargins(0, 0, 0, 0)
    right.setSpacing(10)
    title = shadowed(label(app.tr(f"settings.{section}"), "h1"))
    right.addWidget(title)
    scroll = SmoothScroll()
    right.addWidget(scroll, 1)
    row.addLayout(right, 1)

    # every category is built at once: some switches follow ones in another category
    found = general.sections(app)
    found["appearance"] = appearance.cards(app)
    holders = {}
    for key in CATEGORIES:
        holder = QWidget(page)
        col = QVBoxLayout(holder)
        col.setContentsMargins(0, 0, 8, 8)
        col.setSpacing(12)
        for card in found.get(key, []):
            col.addWidget(card)
        col.addStretch()
        holder.hide()
        holders[key] = holder
    scroll.setWidget(holders[section])
    holders[section].show()

    def show(key, animate=True):
        if scroll.widget() is holders[key]:
            app.settings_section = page.section = key
            return
        shown = getattr(page, "section", None)
        before = CATEGORIES.index(shown) if shown in CATEGORIES else 0
        after = CATEGORIES.index(key)

        def change():
            old = scroll.takeWidget()
            if old is not None:
                old.setParent(page)   # kept for later, out of sight
                old.hide()
            scroll.setWidget(holders[key])
            holders[key].show()
            title.setText(app.tr(f"settings.{key}"))

        app.settings_section = page.section = key
        if animate:
            slide_to(scroll, change, dy=1 if after > before else -1, then=lambda: tabs.pick(key))
        else:
            change()
            tabs.pick(key, animate=False)

    tabs.picked.connect(show)
    app.settings_section = page.section = section
    page.show_section = show
    return page
