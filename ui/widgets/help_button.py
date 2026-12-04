"""
Reusable "(?)" help button.

Drop a HelpButton next to any control to move long explanatory text out of
the main layout. Behaviour:
    - Hover: the help card appears; moving the mouse away hides it.
    - Click: pins the card open so it stays after the mouse leaves; click
      again to close it. Esc, clicking elsewhere, or moving/leaving the
      window also closes a pinned card.

Usage:
    help_btn = HelpButton("Toggle this snippet on or off.", title="Enabled", parent=self)
    row.addWidget(help_btn)
"""
from PySide6.QtWidgets import QApplication, QToolButton, QWidget, QFrame, QLabel, QVBoxLayout
from PySide6.QtCore import Qt, QSize, QPoint, QEvent, QTimer
from PySide6.QtGui import QGuiApplication

from .password_field import svg_icon

HELP_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"
    fill="none" stroke="{stroke}" stroke-width="2"
    stroke-linecap="round" stroke-linejoin="round">
  <circle cx="12" cy="12" r="10"/>
  <path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/>
  <path d="M12 17h.01"/>
</svg>"""

# Widest the popup card may grow before its text wraps.
POPUP_MAX_WIDTH = 340

# Gap between the button and the popup, and between the popup and screen edges.
POPUP_GAP = 6

# Hover delay before the card appears, so sweeping the mouse past does not flash it.
HOVER_DELAY_MS = 150


class HelpPopup(QWidget):
    """
    Frameless help card. Uses a tooltip-style window so it never grabs the
    mouse or keyboard; the owning HelpButton decides when it shows and hides.
    """

    def __init__(self, text: str, title: str = "", parent=None):
        super().__init__(parent, Qt.ToolTip | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.card = QFrame(self)
        self.card.setObjectName("HelpPopupCard")
        outer.addWidget(self.card)

        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)

        self.title_label = QLabel(self.card)
        self.title_label.setObjectName("HelpPopupTitle")
        layout.addWidget(self.title_label)

        self.body_label = QLabel(self.card)
        self.body_label.setObjectName("HelpPopupBody")
        self.body_label.setWordWrap(True)
        self.body_label.setTextFormat(Qt.AutoText)
        self.body_label.setMaximumWidth(POPUP_MAX_WIDTH)
        layout.addWidget(self.body_label)

        self.set_content(text, title)
        self.applyStyles()

    def set_content(self, text: str, title: str = "") -> None:
        self.title_label.setText(title)
        self.title_label.setVisible(bool(title))
        self.body_label.setText(text)

    def applyStyles(self) -> None:
        from ui.theme_manager import ThemeManager
        ThemeManager.apply_fonts(self, default_size="small")

    def show_below(self, anchor: QWidget) -> None:
        """Show the popup under *anchor*, kept fully on the anchor's screen."""
        self.adjustSize()
        size = self.sizeHint()

        anchor_rect = anchor.rect()
        pos = anchor.mapToGlobal(QPoint(0, anchor_rect.height() + POPUP_GAP))

        screen = QGuiApplication.screenAt(anchor.mapToGlobal(anchor_rect.center()))
        screen = screen or QGuiApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            # Flip above the button when there is no room below
            if pos.y() + size.height() > avail.bottom() - POPUP_GAP:
                pos.setY(anchor.mapToGlobal(QPoint(0, 0)).y() - size.height() - POPUP_GAP)
            pos.setX(max(avail.left() + POPUP_GAP,
                         min(pos.x(), avail.right() - size.width() - POPUP_GAP)))
            pos.setY(max(avail.top() + POPUP_GAP, pos.y()))

        self.move(pos)
        self.show()
        self.raise_()


class HelpButton(QToolButton):
    """Small "(?)" icon button that shows a HelpPopup on hover and pins it on click."""

    def __init__(self, text: str, title: str = "", icon_size: int = 16, parent=None):
        super().__init__(parent)
        self.setObjectName("HelpBtn")
        self.help_text = text
        self.help_title = title
        self.icon_px = icon_size
        self.popup = None
        self.pinned = False
        self.watching = False

        self.hover_timer = QTimer(self)
        self.hover_timer.setSingleShot(True)
        self.hover_timer.setInterval(HOVER_DELAY_MS)
        self.hover_timer.timeout.connect(self.show_popup)

        self.setCursor(Qt.PointingHandCursor)
        self.setAutoRaise(True)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(f"Help: {title}" if title else "Help")
        self.setAccessibleDescription(text)
        self.clicked.connect(self.toggle_pinned)

        self.applyStyles()

    # ----- Public API -----
    def set_help_text(self, text: str, title: str | None = None) -> None:
        """Replace the popup text (and optionally the title)."""
        self.help_text = text
        if title is not None:
            self.help_title = title
        self.setAccessibleDescription(text)
        if self.popup is not None:
            self.popup.set_content(self.help_text, self.help_title)

    def is_popup_visible(self) -> bool:
        return self.popup is not None and self.popup.isVisible()

    # ----- Show / hide -----
    def show_popup(self) -> None:
        if self.popup is None:
            self.popup = HelpPopup(self.help_text, self.help_title, parent=self)
        else:
            self.popup.set_content(self.help_text, self.help_title)
            self.popup.applyStyles()
        self.popup.show_below(self)
        self.start_watching()

    def hide_popup(self) -> None:
        self.hover_timer.stop()
        self.pinned = False
        if self.popup is not None:
            self.popup.hide()
        self.stop_watching()

    def toggle_pinned(self) -> None:
        """Click: pin the card open, or close it if it is already pinned."""
        self.hover_timer.stop()
        if self.pinned:
            self.hide_popup()
            return
        self.pinned = True
        if not self.is_popup_visible():
            self.show_popup()

    # ----- Hover -----
    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        if not self.is_popup_visible():
            self.hover_timer.start()

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self.hover_timer.stop()
        if not self.pinned:
            self.hide_popup()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.hide_popup()

    # ----- Dismiss a pinned card from elsewhere -----
    def start_watching(self) -> None:
        if not self.watching:
            QApplication.instance().installEventFilter(self)
            self.watching = True

    def stop_watching(self) -> None:
        if self.watching:
            QApplication.instance().removeEventFilter(self)
            self.watching = False

    def eventFilter(self, obj, event) -> bool:
        etype = event.type()
        if etype == QEvent.MouseButtonPress:
            # Presses on this button are handled by clicked -> toggle_pinned
            local = self.mapFromGlobal(event.globalPosition().toPoint())
            if not self.rect().contains(local):
                self.hide_popup()
        elif etype == QEvent.KeyPress and event.key() == Qt.Key_Escape:
            self.hide_popup()
            return True
        elif obj is self.window() and etype in (QEvent.Move, QEvent.Resize, QEvent.WindowDeactivate):
            self.hide_popup()
        elif etype == QEvent.ApplicationDeactivate:
            self.hide_popup()
        return False

    # ----- Styling -----
    def applyStyles(self) -> None:
        """Re-tint the icon in the active theme's icon colour."""
        self.setIcon(svg_icon(HELP_SVG))
        self.setIconSize(QSize(self.icon_px, self.icon_px))
        self.setFixedSize(self.icon_px + 8, self.icon_px + 8)
