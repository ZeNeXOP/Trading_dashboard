"""
Helper utilities for discovering instruments for any supported index.
Used to fetch the current spot price, determine ATM strikes, and build
the option subscription universe (ATM ± configurable strikes).
"""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional

import upstox_client

from config import ACCESS_TOKEN


class InstrumentManager:
    """Fetches spot and option chain metadata using Upstox REST APIs."""

    def __init__(
        self,
        instrument_key: str,
        strike_range: int,
        strike_step: int,
    ):
        configuration = upstox_client.Configuration()
        configuration.access_token = ACCESS_TOKEN
        api_client = upstox_client.ApiClient(configuration)

        self.instrument_key = instrument_key
        self.strike_range = strike_range
        self.strike_step = strike_step or 50

        self.market_api = upstox_client.MarketQuoteV3Api(api_client)
        self.options_api = upstox_client.OptionsApi(api_client)

    # ------------------------------------------------------------------
    def build_universe(self) -> Dict:
        """
        Returns spot metadata plus ATM ± strike_range option contracts.
        """
        spot = self.get_spot_price()
        expiry = self.get_nearest_expiry()

        if spot is None or expiry is None:
            return {"spot": spot, "expiry": expiry, "atm": None, "options": []}

        atm_strike = self._round_to_strike(spot, self.strike_step)
        min_strike = atm_strike - self.strike_range * self.strike_step
        max_strike = atm_strike + self.strike_range * self.strike_step

        options = self._collect_options(expiry, min_strike, max_strike)

        return {
            "spot": spot,
            "expiry": expiry,
            "atm": atm_strike,
            "options": options,
        }

    def get_spot_price(self) -> Optional[float]:
        """Returns the latest index spot price."""
        try:
            response = self.market_api.get_ltp(
                instrument_key=self.instrument_key
            )
            data = response.data or {}
            payload = (
                data.get(self.instrument_key.replace("|", ":"))
                or data.get(self.instrument_key)
                or {}
            )

            if hasattr(payload, "last_price"):
                return payload.last_price
            if hasattr(payload, "to_dict"):
                return payload.to_dict().get("last_price")
            if isinstance(payload, dict):
                return payload.get("last_price")
            return None
        except Exception:  # pylint: disable=broad-except
            return None

    def get_nearest_expiry(self) -> Optional[str]:
        """Returns the nearest expiry date (YYYY-MM-DD) for options."""
        try:
            contracts = self.options_api.get_option_contracts(
                self.instrument_key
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

    def _collect_options(
        self, expiry: str, min_strike: float, max_strike: float
    ) -> List[Dict]:
        """Fetches option chain and filters strikes within range."""
        try:
            option_chain = self.options_api.get_put_call_option_chain(
                self.instrument_key, expiry
            )
        except Exception:  # pylint: disable=broad-except
            return []

        instruments: List[Dict] = []
        for strike_data in option_chain.data or []:
            strike_price = strike_data.strike_price
            if strike_price is None:
                continue
            if strike_price < min_strike or strike_price > max_strike:
                continue

            if strike_data.call_options:
                instruments.append(
                    self._format_option_payload(
                        strike_data.call_options, strike_price, "CE"
                    )
                )
            if strike_data.put_options:
                instruments.append(
                    self._format_option_payload(
                        strike_data.put_options, strike_price, "PE"
                    )
                )

        instruments = [
            inst for inst in instruments if inst.get("instrument_key")
        ]
        return instruments

    @staticmethod
    def _format_option_payload(payload, strike: float, option_type: str):
        """Normalises PutCallOptionChainData to a plain dict."""
        if hasattr(payload, "to_dict"):
            payload = payload.to_dict()

        instrument_key = ""
        if isinstance(payload, dict):
            instrument_key = payload.get("instrument_key", "")

        return {
            "instrument_key": instrument_key,
            "strike": strike,
            "option_type": option_type,
            "display_name": f"{int(strike)} {option_type}",
        }

    @staticmethod
    def _round_to_strike(price: float, step: int) -> int:
        """Rounds spot price to nearest strike increment."""
        return int(round(price / step) * step)
