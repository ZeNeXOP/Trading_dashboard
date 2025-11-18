"""Module A: Data ingestion and persistence."""

from __future__ import annotations

import threading
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from zoneinfo import ZoneInfo

import pandas as pd

from config import (
    CSV_OUTPUT_DIR,
    CSV_PERSISTENCE_ENABLED,
    DATA_BUFFER_MINUTES,
    DATA_TICK_INTERVAL_SECONDS,
)
from csv_persistence import CSVPersistence


class DataIngestion:
    """Maintains rolling in-memory buffers and persists ticks."""

    def __init__(
        self,
        spot_instrument_key: str,
        buffer_minutes: int = DATA_BUFFER_MINUTES,
        tick_interval_seconds: int = DATA_TICK_INTERVAL_SECONDS,
        csv_enabled: bool = CSV_PERSISTENCE_ENABLED,
        csv_dir: str = CSV_OUTPUT_DIR,
    ):
        self.spot_instrument_key = spot_instrument_key
        self.buffer_minutes = buffer_minutes
        self.tick_interval = tick_interval_seconds
        self.lock = threading.Lock()
        self.tz = ZoneInfo("Asia/Kolkata")

        self.option_registry: Dict[str, Dict] = {}
        self.last_logged_minute: Dict[str, datetime] = {}

        self.spot_df = pd.DataFrame(columns=["timestamp", "ltp"])
        self.options_df = pd.DataFrame(
            columns=[
                "timestamp",
                "instrument_key",
                "ltp",
                "bid",
                "ask",
                "mid",
                "oi",
            ]
        )

        self.csv = CSVPersistence(csv_dir) if csv_enabled else None

    # ------------------------------------------------------------------
    def register_options(self, option_instruments: List[Dict]):
        """Registers the metadata for option instruments."""
        with self.lock:
            for instrument in option_instruments:
                key = instrument.get("instrument_key")
                if not key:
                    continue
                self.option_registry[key] = instrument

    def process_tick(self, instrument_key: str, market_data: Dict):
        """Processes every tick pushed from WebSocket."""
        timestamp = datetime.now(self.tz)
        minute_bucket = timestamp.replace(second=0, microsecond=0)

        if instrument_key == self.spot_instrument_key:
            self._update_spot(minute_bucket, market_data)
        elif instrument_key in self.option_registry:
            self._update_option(instrument_key, minute_bucket, market_data)

    # ------------------------------------------------------------------
    def _update_spot(self, minute_bucket: datetime, market_data: Dict):
        ltp = self._to_float(market_data.get("ltp"))
        close = self._to_float(market_data.get("close"))
        if ltp is None:
            ltp = close
        if ltp is None:
            return

        row = {"timestamp": minute_bucket, "ltp": ltp}

        with self.lock:
            self.spot_df = pd.concat(
                [self.spot_df, pd.DataFrame([row])]
            ).reset_index(drop=True)
            self._trim_buffer("spot")

        if self._should_log(
            self.spot_instrument_key, minute_bucket
        ) and self.csv:
            csv_row = {**row, "timestamp": minute_bucket.isoformat()}
            self.csv.append_spot(csv_row)

    def _update_option(
        self, instrument_key: str, minute_bucket: datetime, market_data: Dict
    ):
        ltp = self._to_float(market_data.get("ltp"))
        if ltp is None:
            return

        bid = self._to_float(market_data.get("bid"))
        ask = self._to_float(market_data.get("ask"))
        mid = self._mid_price(bid, ask)
        oi = self._to_float(market_data.get("oi"))
        row = {
            "timestamp": minute_bucket,
            "instrument_key": instrument_key,
            "ltp": ltp,
            "bid": bid,
            "ask": ask,
            "mid": mid,
            "oi": oi,
        }

        with self.lock:
            self.options_df = pd.concat(
                [self.options_df, pd.DataFrame([row])]
            ).reset_index(drop=True)
            self._trim_buffer("options")

        if self._should_log(instrument_key, minute_bucket) and self.csv:
            csv_row = {**row, "timestamp": minute_bucket.isoformat()}
            self.csv.append_option(csv_row)

    # ------------------------------------------------------------------
    def _trim_buffer(self, buffer_name: str):
        cutoff = datetime.now(self.tz) - timedelta(minutes=self.buffer_minutes)
        if buffer_name == "spot":
            self.spot_df = self.spot_df[
                self.spot_df["timestamp"] >= cutoff
            ].reset_index(drop=True)
        else:
            self.options_df = self.options_df[
                self.options_df["timestamp"] >= cutoff
            ].reset_index(drop=True)

    def _should_log(
        self, instrument_key: str, minute_bucket: datetime
    ) -> bool:
        last = self.last_logged_minute.get(instrument_key)
        if last == minute_bucket:
            return False
        self.last_logged_minute[instrument_key] = minute_bucket
        return True

    # ------------------------------------------------------------------
    @staticmethod
    def _to_float(value):
        if value in (None, "", "-", "—"):
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _mid_price(bid, ask):
        if bid is None or ask is None:
            return None
        return round((bid + ask) / 2, 2)

    # ------------------------------------------------------------------
    def get_spot_history(self) -> pd.DataFrame:
        with self.lock:
            return self.spot_df.copy()

    def get_option_history(
        self, instrument_key: Optional[str] = None
    ) -> pd.DataFrame:
        with self.lock:
            if instrument_key is None:
                return self.options_df.copy()
            return self.options_df[
                self.options_df["instrument_key"] == instrument_key
            ].copy()

    def get_latest_spot_snapshot(self) -> Optional[Dict]:
        with self.lock:
            if self.spot_df.empty:
                return None
            last = self.spot_df.iloc[-1]
            prev = self.spot_df.iloc[-2] if len(self.spot_df) > 1 else None

        ltp = last["ltp"]
        prev_ltp = prev["ltp"] if prev is not None else ltp
        change = ltp - prev_ltp
        change_pct = (change / prev_ltp * 100) if prev_ltp else 0

        return {
            "ltp": ltp,
            "change": change,
            "change_percent": change_pct,
            "timestamp": last["timestamp"],
        }

    def get_latest_option_snapshot(
        self, instrument_key: str
    ) -> Optional[Dict]:
        with self.lock:
            df = self.options_df[
                self.options_df["instrument_key"] == instrument_key
            ]
            if df.empty:
                return None
            last = df.iloc[-1]
            prev = df.iloc[-2] if len(df) > 1 else None

        ltp = last["ltp"]
        prev_ltp = prev["ltp"] if prev is not None else ltp
        change = ltp - prev_ltp
        change_pct = (change / prev_ltp * 100) if prev_ltp else 0
        return {
            "ltp": ltp,
            "change": change,
            "change_percent": change_pct,
            "bid": last.get("bid"),
            "ask": last.get("ask"),
            "mid": last.get("mid"),
            "oi": last.get("oi"),
            "timestamp": last["timestamp"],
        }
