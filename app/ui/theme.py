"""Color palette, font, and spacing constants for the CashCompass UI.

All UI code must reference these constants — never hardcode hex values.
"""


class Colors:
    """Dark theme color palette."""

    BACKGROUND = "#1E1E2E"
    SURFACE = "#282840"
    SURFACE_HOVER = "#313150"
    PRIMARY = "#7C5CFC"
    PRIMARY_LIGHT = "#9D84FD"
    SUCCESS = "#4ADE80"
    DANGER = "#F87171"
    WARNING = "#FBBF24"
    TEXT_PRIMARY = "#E2E2F0"
    TEXT_SECONDARY = "#8888A0"
    BORDER = "#3A3A52"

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

    FAMILY = "Inter"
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
