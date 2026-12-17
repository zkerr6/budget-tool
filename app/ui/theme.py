"""Color palette, font, and spacing constants for the CashCompass UI.

All UI code must reference these constants — never hardcode hex values.
"""


class Colors:
    """Desktop palette."""

    BACKGROUND = "#F3F6F9"
    SURFACE = "#FFFFFF"
    SURFACE_HOVER = "#E4F3F0"
    PRIMARY = "#12655D"
    PRIMARY_LIGHT = "#BDECE2"
    SUCCESS = "#189884"
    DANGER = "#C55537"
    WARNING = "#E89142"
    TEXT_PRIMARY = "#172D42"
    TEXT_SECONDARY = "#536A7D"
    BORDER = "#D7E0E8"
    BLUE = "#487CC4"
    TRACK = "#EAF0F5"

    CATEGORY_PALETTE = [
        "#F97316",  # Restaurants
        "#22C55E",  # Groceries
        "#3B82F6",  # Housing
        "#EAB308",  # Transportation
        "#6366F1",  # Utilities
        "#EC4899",  # Entertainment
        "#8B5CF6",  # Shopping
        "#14B8A6",  # Health
        "#4ADE80",  # Income
        "#64748B",  # Transfers
        "#8888A0",  # Uncategorized
    ]


class Fonts:
    """Typography constants."""

    FAMILY = "Segoe UI"
    FAMILY_MONO = "Consolas"
    SIZE_HEADING = 18
    SIZE_BODY = 14
    SIZE_CAPTION = 12


class Spacing:
    """Layout spacing constants (pixels)."""

    BASE = 8
    CARD_PADDING = 16
    PANEL_GAP = 12
    BORDER_RADIUS_CARD = 8
    BORDER_RADIUS_BUTTON = 6
    BORDER_RADIUS_INPUT = 4


def desktop_style() -> str:
    c = Colors
    return f"""
        QMainWindow, #workspace, QTabWidget::pane, #overview {{
            background: {c.BACKGROUND}; border: none;
        }}
        QWidget {{ color: {c.TEXT_PRIMARY}; font-family: "{Fonts.FAMILY}"; font-size: 13px; }}
        QDialog, QMenu, QMenuBar, QComboBox QAbstractItemView {{
            background: {c.SURFACE}; color: {c.TEXT_PRIMARY};
        }}
        QTabBar::tab {{
            padding: 7px 15px; border-bottom: 2px solid transparent;
            color: {c.TEXT_SECONDARY}; font-weight: 600;
        }}
        QTabBar::tab:selected {{ border-bottom-color: {c.PRIMARY}; color: {c.PRIMARY}; }}
        QTabBar::tab:hover, QMenu::item:selected {{ background: {c.SURFACE_HOVER}; color: {c.PRIMARY}; }}
        QPushButton, QLineEdit, QComboBox, QDateEdit, QToolButton#accounts {{
            background: {c.SURFACE}; border: 1px solid {c.BORDER};
            border-radius: 5px; padding: 4px 8px; min-height: 20px;
        }}
        QComboBox, QDateEdit {{ padding-right: 18px; }}
        QPushButton:hover, QPushButton:focus, QLineEdit:focus, QComboBox:focus,
        QToolButton#accounts:hover, QDateEdit:focus {{ border-color: {c.SUCCESS}; }}
        QPushButton:disabled {{ color: {c.TEXT_SECONDARY}; background: {c.TRACK}; }}
        QPushButton#primaryAction {{
            color: {c.SURFACE}; background: {c.PRIMARY}; border-color: {c.PRIMARY};
            font-weight: 600; padding: 5px 16px;
        }}
        QPushButton#primaryAction:hover {{ background: {c.SUCCESS}; }}
        QPushButton:checked {{ background: {c.SURFACE_HOVER}; color: {c.PRIMARY}; border-color: {c.SUCCESS}; }}
        QTableWidget {{
            background: {c.SURFACE}; border: 1px solid {c.BORDER};
            gridline-color: {c.TRACK}; selection-color: {c.TEXT_PRIMARY};
            selection-background-color: {c.PRIMARY_LIGHT}; alternate-background-color: {c.BACKGROUND};
        }}
        QHeaderView::section {{
            background: {c.TRACK}; color: {c.TEXT_SECONDARY};
            font-weight: 600; padding: 4px; border: none; border-right: 1px solid {c.BORDER};
        }}
        QLabel#secondary, QStatusBar {{ color: {c.TEXT_SECONDARY}; font-size: 12px; }}
    """
