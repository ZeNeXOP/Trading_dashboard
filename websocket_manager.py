import threading
from typing import Dict, Optional, Tuple

import upstox_client

from config import ACCESS_TOKEN
from market_data_manager import MarketDataManager


class WebSocketManager:
    """Manages WebSocket connection in a background thread."""

    def __init__(
        self,
        data_manager: MarketDataManager,
        ingestion_handler=None,
    ):
        self.data_manager = data_manager
        self.ingestion_handler = ingestion_handler
        self.streamer = None
        self.thread = None
        self.running = False

    # ------------------------------------------------------------------
    def on_message(self, message):
        """Parse and route incoming feed messages."""
        if not isinstance(message, Dict):
            return

        feeds = self._extract_payloads(message)
        if not feeds:
            return

        for instrument_key, payload in feeds:
            normalized = self._normalize_feed(payload)
            if not normalized:
                continue
            normalized_key = instrument_key.replace(":", "|")
            self.data_manager.update_data(normalized_key, normalized)
            if self.ingestion_handler:
                self.ingestion_handler.process_tick(
                    normalized_key, normalized
                )

    def on_error(self, error):
        print(f"❌ WebSocket Error: {error}")
        self.data_manager.set_connected(False)

    def on_close(self, close_status_code, close_msg):
        print(f"✗ WebSocket closed: {close_msg}")
        self.data_manager.set_connected(False)

    def start(self, instrument_keys, mode="full"):
        """Start WebSocket in a background thread."""

        def run_websocket():
            try:
                configuration = upstox_client.Configuration()
                configuration.access_token = ACCESS_TOKEN

                self.streamer = upstox_client.MarketDataStreamerV3(
                    upstox_client.ApiClient(configuration),
                    instrument_keys,
                    mode,
                )

                self.streamer.on("message", self.on_message)
                self.streamer.on("error", self.on_error)
                self.streamer.on("close", self.on_close)

                print("✓ WebSocket thread started")
                self.data_manager.set_connected(True)
                self.running = True

                self.streamer.connect()
            except Exception as exc:  # pylint: disable=broad-except
                print(f"❌ WebSocket failed: {exc}")
                self.data_manager.set_connected(False)

        self.thread = threading.Thread(target=run_websocket, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False
        if self.streamer:
            self.streamer.disconnect()

    # ------------------------------------------------------------------
    def _extract_payloads(self, message: Dict) -> list:
        payloads = []

        if "feeds" in message:
            for key, data in message["feeds"].items():
                payloads.append((key, data))
        elif "data" in message:
            data_obj = message["data"] or {}
            if isinstance(data_obj, list):
                for entry in data_obj:
                    key = entry.get("instrument_key") or entry.get(
                        "instrumentKey"
                    )
                    if key:
                        payloads.append((key, entry))
            elif isinstance(data_obj, dict):
                key = data_obj.get("instrument_key") or data_obj.get(
                    "instrumentKey"
                )
                if key:
                    payloads.append((key, data_obj))

        return payloads

    def _normalize_feed(self, feed_payload: Dict) -> Optional[Dict]:
        if "ltpc" in feed_payload:
            return self._ltpc_to_dict(feed_payload["ltpc"])
        if "ff" in feed_payload:
            return self._parse_full_feed(feed_payload["ff"])
        if "fullFeed" in feed_payload:
            return self._parse_full_feed(feed_payload["fullFeed"])
        return None

    @staticmethod
    def _ltpc_to_dict(ltpc: Dict) -> Dict:
        ltp = ltpc.get("ltp")
        close = ltpc.get("cp", 0)

        if not ltp:
            ltp = close or 0

        change = ltp - close if close else 0
        change_pct = (change / close * 100) if close else 0
        return {
            "ltp": ltp,
            "close": close,
            "change": change,
            "change_percent": change_pct,
            "bid": ltpc.get("bid"),
            "ask": ltpc.get("ask"),
        }

    def _parse_full_feed(self, full_feed: Dict) -> Dict:
        market_ff = full_feed.get("marketFF", {})
        ltpc = market_ff.get("ltpc", {})
        market_data = self._ltpc_to_dict(ltpc)

        bid, ask = self._extract_bid_ask(market_ff)
        market_data["bid"] = bid
        market_data["ask"] = ask
        market_data["oi"] = market_ff.get("oi")
        return market_data

    @staticmethod
    def _extract_bid_ask(
        market_ff: Dict,
    ) -> Tuple[Optional[float], Optional[float]]:
        market_level = market_ff.get("marketLevel", {})
        bid_ask_quotes = market_level.get("bidAskQuote") or []
        if bid_ask_quotes:
            bid = bid_ask_quotes[0].get("bidP")
            ask = bid_ask_quotes[0].get("askP")
            return bid, ask

        depth = market_ff.get("depth", {})
        buy = depth.get("buy") or []
        sell = depth.get("sell") or []
        bid = buy[0].get("price") if buy else None
        ask = sell[0].get("price") if sell else None
        return bid, ask
