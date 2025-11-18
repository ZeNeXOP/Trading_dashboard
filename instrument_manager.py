"""
Utility helpers for discovering instruments via the official Upstox
OpenAPI. We fetch the current NIFTY spot, determine ATM strike, and
build a list of option contracts (ATM ± 20 strikes) for the nearest
expiry.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional

import upstox_client

from config import ACCESS_TOKEN, NIFTY_INSTRUMENT_KEY, OPTION_STRIKE_RANGE


@dataclass
class OptionInstrument:
    instrument_key: str
    strike: float
    option_type: str  # "CE" or "PE"
    display_name: str


class InstrumentManager:
    """Fetches spot and option chain metadata using Upstox REST APIs."""

    def __init__(self):
        configuration = upstox_client.Configuration()
        configuration.access_token = ACCESS_TOKEN
        api_client = upstox_client.ApiClient(configuration)

        self.market_api = upstox_client.MarketQuoteV3Api(api_client)
        self.options_api = upstox_client.OptionsApi(api_client)

    # ------------------------------------------------------------------
    def get_spot_price(self) -> Optional[float]:
        """Returns the latest NIFTY spot price."""
        try:
            response = self.market_api.get_ltp(
                instrument_key=NIFTY_INSTRUMENT_KEY
            )
            data = response.data or {}
            payload = (
                data.get(NIFTY_INSTRUMENT_KEY.replace("|", ":"))
                or data.get(NIFTY_INSTRUMENT_KEY)
                or {}
            )

            if hasattr(payload, "last_price"):
                return payload.last_price
            if hasattr(payload, "to_dict"):
                return payload.to_dict().get("last_price")
            return payload.get("last_price") if isinstance(payload, dict) else None
        except Exception:  # pylint: disable=broad-except
            return None

    def get_nearest_expiry(self) -> Optional[str]:
        """Returns the nearest expiry date (YYYY-MM-DD) for NIFTY options."""
        try:
            contracts = self.options_api.get_option_contracts(
                NIFTY_INSTRUMENT_KEY
            )
            expiries = [
                contract.expiry
                for contract in (contracts.data or [])
                if contract.expiry is not None
            ]
            if not expiries:
                return None

            expiries.sort()
            nearest = expiries[0]
            if isinstance(nearest, datetime):
                return nearest.strftime("%Y-%m-%d")
            return str(nearest)
        except Exception:  # pylint: disable=broad-except
            return None

    def build_option_universe(
        self, strike_range: int = OPTION_STRIKE_RANGE
    ) -> List[OptionInstrument]:
        """Returns ATM ± strike_range strikes for the nearest expiry."""
        spot = self.get_spot_price()
        expiry = self.get_nearest_expiry()

        if spot is None or expiry is None:
            return []

        atm_strike = self._round_to_strike(spot)
        min_strike = atm_strike - strike_range * 50
        max_strike = atm_strike + strike_range * 50

        try:
            option_chain = self.options_api.get_put_call_option_chain(
                NIFTY_INSTRUMENT_KEY, expiry
            )
        except Exception:  # pylint: disable=broad-except
            return []

        instruments: List[OptionInstrument] = []
        for strike_data in option_chain.data or []:
            strike_price = strike_data.strike_price
            if strike_price is None:
                continue
            if strike_price < min_strike or strike_price > max_strike:
                continue

            if strike_data.call_options:
                instruments.append(
                    self._to_option_instrument(
                        strike_data.call_options, strike_price, "CE"
                    )
                )
            if strike_data.put_options:
                instruments.append(
                    self._to_option_instrument(
                        strike_data.put_options, strike_price, "PE"
                    )
                )

        # Filter out None entries
        instruments = [inst for inst in instruments if inst.instrument_key]
        return instruments

    # ------------------------------------------------------------------
    @staticmethod
    def _to_option_instrument(payload, strike: float, option_type: str):
        """Transforms PutCallOptionChainData to OptionInstrument."""
        instrument_key = ""
        if hasattr(payload, "instrument_key"):
            instrument_key = payload.instrument_key
        elif isinstance(payload, dict):
            instrument_key = payload.get("instrument_key", "")

        display = f"{int(strike)} {option_type}"
        return OptionInstrument(
            instrument_key=instrument_key,
            strike=strike,
            option_type=option_type,
            display_name=display,
        )

    @staticmethod
    def _round_to_strike(price: float, step: int = 50) -> int:
        """Rounds spot price to nearest strike increment."""
        return int(round(price / step) * step)


def fetch_option_group() -> Dict:
    """
    Helper that builds a group configuration compatible with dashboard_config.
    """
    manager = InstrumentManager()
    instruments = manager.build_option_universe()
    option_entries = [
        {
            "instrument_key": inst.instrument_key,
            "display_name": f"{int(inst.strike)} {inst.option_type}",
            "font_size": 14,
            "enabled": True,
        }
        for inst in instruments
        if inst.instrument_key
    ]

    return {
        "title": "Options (ATM ±20)",
        "instruments": option_entries,
    }

