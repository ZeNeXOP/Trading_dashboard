"""
Dashboard Configuration
Define what instruments to display and how they should be rendered.
This is the single source of truth - add new instruments here,
UI updates automatically.
"""

# Define instrument groups and their display properties
# Dynamic option group is appended (ATM ± 20 strikes)
OPTION_GROUP = None
ALL_OPTION_INSTRUMENTS = []

try:
    from instrument_manager import fetch_option_group

    option_group = fetch_option_group()
    if option_group.get("instruments"):
        ALL_OPTION_INSTRUMENTS = option_group["instruments"]
        option_group["instruments"] = []  # will populate after slicing
        OPTION_GROUP = option_group
except Exception:  # pylint: disable=broad-except
    OPTION_GROUP = None

INSTRUMENT_GROUPS = {
    "indices": {
        "title": "Indices",
        "instruments": [
            {
                "instrument_key": "NSE_INDEX|Nifty 50",
                "display_name": "NIFTY 50",
                "font_size": 18,
                "enabled": True
            },
            # Add more indices here - they'll automatically appear in UI
            # {
            #     "instrument_key": "NSE_INDEX|Nifty Bank",
            #     "display_name": "BANK NIFTY",
            #     "font_size": 18,
            #     "enabled": False
            # },
        ]
    },
}


def _slice_display_options(window: int = 2):
    """Keep only ATM ± window strikes for display."""
    if not ALL_OPTION_INSTRUMENTS or OPTION_GROUP is None:
        return

    try:
        strikes = {}
        for inst in ALL_OPTION_INSTRUMENTS:
            parts = inst.get("display_name", "").split()
            if len(parts) < 2:
                continue
            strike = float(parts[0])
            strikes.setdefault(strike, []).append(inst)

        sorted_strikes = sorted(strikes.keys())
        if not sorted_strikes:
            return

        # ATM is the middle strike; options list is centered around ATM
        mid_index = len(sorted_strikes) // 2
        min_index = max(0, mid_index - window)
        max_index = min(len(sorted_strikes) - 1, mid_index + window)
        min_strike = sorted_strikes[min_index]
        max_strike = sorted_strikes[max_index]

        display = []
        for strike in sorted_strikes:
            if min_strike <= strike <= max_strike:
                display.extend(strikes[strike])

        OPTION_GROUP["title"] = "Options (ATM ±2)"
        OPTION_GROUP["instruments"] = display
    except Exception:
        OPTION_GROUP["instruments"] = ALL_OPTION_INSTRUMENTS


if OPTION_GROUP:
    _slice_display_options(window=2)
    INSTRUMENT_GROUPS["options"] = OPTION_GROUP

# Get all enabled instruments for WebSocket subscription


def get_enabled_instruments():
    """Returns list of instrument keys that are enabled"""
    instruments = []
    for group_name, group_data in INSTRUMENT_GROUPS.items():
        if group_name == "options" and ALL_OPTION_INSTRUMENTS:
            source = ALL_OPTION_INSTRUMENTS
        else:
            source = group_data["instruments"]

        for instrument in source:
            if instrument.get("enabled", True):
                instruments.append(instrument["instrument_key"])
    return instruments

# Get display configuration for an instrument


def get_instrument_config(instrument_key):
    """Returns display config for a given instrument key"""
    for group_name, group_data in INSTRUMENT_GROUPS.items():
        for instrument in group_data["instruments"]:
            if instrument["instrument_key"] == instrument_key:
                return instrument
    return None

# Get all groups


def get_all_groups():
    """Returns all instrument groups"""
    return INSTRUMENT_GROUPS


def get_all_option_instruments():
    """Returns the full ATM ±20 option list."""
    return ALL_OPTION_INSTRUMENTS.copy()
