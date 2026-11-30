"""A light stylesheet so the native chrome sits quietly around the editor."""

from __future__ import annotations

from PyQt6.QtWidgets import QApplication

STYLE = """
#documentsSidebar {
    background: palette(window);
    border-right: 1px solid palette(mid);
}
#sidebarHeading {
    font-size: 15px;
    font-weight: 600;
}
#sidebarSection {
    color: palette(placeholder-text);
    font-size: 11px;
    font-weight: 600;
    text-transform: uppercase;
}
#documentsSidebar QPushButton {
    text-align: left;
    padding: 6px 10px;
}
#primaryButton {
    font-weight: 600;
}
#linkButton {
    border: none;
    background: transparent;
    color: palette(link);
}
#paperList {
    border: none;
    background: transparent;
}
#paperList::item {
    padding: 6px 4px;
    border-radius: 6px;
}
#modeBar {
    spacing: 4px;
    padding: 2px 8px;
}
#modeBar QToolButton {
    padding: 4px 12px;
}
"""


def apply_style(app: QApplication) -> None:
    app.setStyleSheet(STYLE)
