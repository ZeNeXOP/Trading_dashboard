"""Utility helpers for CSV persistence."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Dict, List


class CSVPersistence:
    """Append-only CSV writer with automatic header handling."""

    def __init__(self, base_dir: str):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.nifty_file = self.base_dir / "nifty_ticks.csv"
        self.option_file = self.base_dir / "options_data.csv"

    def append_nifty(self, row: Dict):
        headers = ["timestamp", "ltp"]
        self._append_row(self.nifty_file, headers, row)

    def append_option(self, row: Dict):
        headers = [
            "timestamp",
            "instrument_key",
            "ltp",
            "bid",
            "ask",
            "mid",
            "oi",
        ]
        self._append_row(self.option_file, headers, row)

    def _append_row(self, filepath: Path, headers: List[str], row: Dict):
        file_exists = filepath.exists()
        with filepath.open("a", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=headers)
            if not file_exists:
                writer.writeheader()
            safe_row = {key: row.get(key) for key in headers}
            writer.writerow(safe_row)
            handle.flush()
