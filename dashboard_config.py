"""
Dashboard Configuration
Define what instruments to display and how they should be rendered.
This is the single source of truth - add new instruments here,
UI updates automatically.
"""

# Define instrument groups and their display properties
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
    # Future groups - add here as you scale
    # "options": {
    #     "title": "Options",
    #     "instruments": [
    #         {
    #             "instrument_key": "NSE_FO|12345",
    #             "display_name": "NIFTY 25000 CE",
    #             "font_size": 16,
    #             "enabled": True
    #         },
    #     ]
    # },
    # "futures": {
    #     "title": "Futures",
    #     "instruments": [...]
    # },
}

# Get all enabled instruments for WebSocket subscription


def get_enabled_instruments():
    """Returns list of instrument keys that are enabled"""
    instruments = []
    for group_name, group_data in INSTRUMENT_GROUPS.items():
        for instrument in group_data["instruments"]:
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
