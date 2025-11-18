import sys
from PyQt5.QtWidgets import (
    QApplication,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont

from dashboard_config import (
    get_all_groups,
    get_enabled_instruments,
    get_instrument_config,
    get_all_option_instruments,
)
from data_ingestion import DataIngestion
from market_data_manager import MarketDataManager
from websocket_manager import WebSocketManager
from config import NIFTY_INSTRUMENT_KEY


class TradingDashboard(QMainWindow):
    def __init__(self):
        super().__init__()

        # Step 1: Create shared data manager
        self.data_manager = MarketDataManager()

        # Step 2: Create ingestion engine and register full option universe
        self.data_ingestion = DataIngestion()
        self.data_ingestion.register_options(get_all_option_instruments())

        # Step 3: Create WebSocket managers with ingestion hook
        self.spot_ws_manager = WebSocketManager(
            self.data_manager, ingestion_handler=self.data_ingestion
        )
        self.option_ws_manager = WebSocketManager(
            self.data_manager, ingestion_handler=self.data_ingestion
        )

        # Window settings
        self.setWindowTitle("Hybrid Trading Dashboard")
        self.setGeometry(100, 100, 900, 600)

        # Create scrollable central widget
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        container = QWidget()
        scroll_area.setWidget(container)
        self.setCentralWidget(scroll_area)

        main_layout = QVBoxLayout()
        container.setLayout(main_layout)

        # ===== HEADER =====
        header = QLabel("📊 Live Trading Dashboard")
        header.setFont(QFont("Arial", 24, QFont.Bold))
        header.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(header)

        # ===== CONNECTION STATUS =====
        self.status_label = QLabel("● Connecting...")
        self.status_label.setFont(QFont("Arial", 12))
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setStyleSheet("color: orange;")
        main_layout.addWidget(self.status_label)

        # ===== DYNAMIC MARKET DATA DISPLAY =====
        # Track labels and which instruments are options
        self.instrument_labels: dict = {}
        self.option_keys = set()

        # Create UI groups dynamically based on config
        instrument_groups = get_all_groups()
        for _, group_data in instrument_groups.items():
            group_box = QGroupBox(group_data["title"])

            if group_data["title"].lower().startswith("options"):
                layout = QVBoxLayout()
                group_box.setLayout(layout)
                self._build_option_grid(layout, group_data["instruments"])
            else:
                layout = QVBoxLayout()
                group_box.setLayout(layout)
                for instrument in group_data["instruments"]:
                    if instrument.get("enabled", True):
                        instrument_key = instrument["instrument_key"]
                        display_name = instrument.get(
                            "display_name", instrument_key
                        )
                        font_size = instrument.get("font_size", 16)
                        label = self._create_label(display_name, font_size)
                        layout.addWidget(label)
                        self.instrument_labels[instrument_key] = label

            if group_box.layout().count() > 0:
                main_layout.addWidget(group_box)

        # ===== CONTROLS =====
        controls_layout = QHBoxLayout()

        # History toggle
        self.history_mode = False
        self.history_btn = QPushButton("Show History (last 120m)")
        self.history_btn.setCheckable(True)
        self.history_btn.toggled.connect(self.toggle_history_mode)
        controls_layout.addWidget(self.history_btn)

        # Exit Button
        exit_btn = QPushButton("Exit")
        exit_btn.setFont(QFont("Arial", 12))
        exit_btn.setStyleSheet(
            "background-color: #ff4444; color: white; padding: 10px;"
        )
        exit_btn.clicked.connect(self.close_application)
        controls_layout.addWidget(exit_btn)

        main_layout.addLayout(controls_layout)
        main_layout.addStretch()

        # Step 4: Start WebSocket in background
        self.start_websocket()

        # Step 5: Setup timer to refresh UI every 100ms
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_ui)
        self.timer.start(100)  # Update every 100ms

    def start_websocket(self):
        """Start WebSocket connection in background - uses config"""
        enabled = get_enabled_instruments()
        option_universe = [
            inst.get("instrument_key")
            for inst in get_all_option_instruments()
            if inst.get("instrument_key")
        ]

        # Ensure we always subscribe to the full option universe
        option_keys = list(dict.fromkeys(option_universe))
        if not option_keys:
            option_keys = [
                key for key in enabled if key != NIFTY_INSTRUMENT_KEY
            ]

        spot_keys = [
            key for key in enabled if key not in set(option_keys)
        ]
        if NIFTY_INSTRUMENT_KEY not in spot_keys:
            spot_keys.append(NIFTY_INSTRUMENT_KEY)

        print(
            f"📡 Subscribing to {len(spot_keys)} spot instruments: "
            f"{', '.join(spot_keys)}"
        )
        if spot_keys:
            self.spot_ws_manager.start(spot_keys, mode="ltpc")

        print(
            f"📡 Subscribing to {len(option_keys)} option instruments"
        )
        if option_keys:
            self.option_ws_manager.start(option_keys, mode="full")

    def update_ui(self):
        """
        Called every 100ms by QTimer.
        Dynamically updates all instrument labels based on config.
        """
        # Update connection status
        if self.data_manager.is_connected():
            self.status_label.setText("● Connected")
            self.status_label.setStyleSheet("color: green;")
        else:
            self.status_label.setText("● Disconnected")
            self.status_label.setStyleSheet("color: red;")

        # Dynamically update all instrument labels
        for instrument_key, label in self.instrument_labels.items():
            instrument_data = self._get_display_data(instrument_key)
            config = get_instrument_config(instrument_key)
            display_name = (
                config.get("display_name", instrument_key)
                if config
                else instrument_key
            )
            is_option = instrument_key in self.option_keys

            if instrument_data:
                text, color = self._format_label_text(
                    display_name, instrument_data, is_option
                )
                label.setText(text)
                label.setStyleSheet(f"color: {color};")
            else:
                label.setText(f"{display_name}: Loading...")
                label.setStyleSheet("color: gray;")

    def close_application(self):
        """Cleanly stop streaming and close the window."""
        print("Shutting down...")
        if getattr(self, "spot_ws_manager", None):
            self.spot_ws_manager.stop()
        if getattr(self, "option_ws_manager", None):
            self.option_ws_manager.stop()
        self.close()

    def toggle_history_mode(self, checked: bool):
        self.history_mode = checked
        if checked:
            self.history_btn.setText("Show Live Data")
        else:
            self.history_btn.setText("Show History (last 120m)")
        self.update_ui()

    def _get_display_data(self, instrument_key: str):
        # History mode always pulls from ingestion buffers
        if self.history_mode and self.data_ingestion:
            if instrument_key == NIFTY_INSTRUMENT_KEY:
                return self.data_ingestion.get_latest_nifty_snapshot()
            return self.data_ingestion.get_latest_option_snapshot(
                instrument_key
            )

        # Live mode prefers real-time data but falls back to last logged value
        live_data = self.data_manager.get_data(instrument_key)
        if live_data and live_data.get("ltp"):
            return live_data

        if self.data_ingestion:
            if instrument_key == NIFTY_INSTRUMENT_KEY:
                snapshot = self.data_ingestion.get_latest_nifty_snapshot()
            else:
                snapshot = self.data_ingestion.get_latest_option_snapshot(
                    instrument_key
                )
            if snapshot:
                return snapshot

        return live_data

    # ------------------------------------------------------------------
    def _create_label(self, display_name: str, font_size: int) -> QLabel:
        label = QLabel(f"{display_name}: Loading...")
        label.setFont(QFont("Arial", font_size, QFont.Bold))
        return label

    def _build_option_grid(self, parent_layout, instruments):
        """Arrange CE/PE pairs side by side."""
        grid = QGridLayout()
        parent_layout.addLayout(grid)

        strikes = {}
        for instrument in instruments:
            if not instrument.get("enabled", True):
                continue
            display_name = instrument.get("display_name", "")
            parts = display_name.split()
            if len(parts) < 2:
                continue
            strike, opt_type = parts[0], parts[1]
            strikes.setdefault(strike, {})[opt_type] = instrument

        row = 0
        for strike in sorted(strikes.keys(), key=lambda x: float(x)):
            ce_inst = strikes[strike].get("CE")
            pe_inst = strikes[strike].get("PE")

            if ce_inst:
                label = self._create_label(ce_inst["display_name"], 14)
                grid.addWidget(label, row, 0)
                self.instrument_labels[ce_inst["instrument_key"]] = label
                self.option_keys.add(ce_inst["instrument_key"])
            if pe_inst:
                label = self._create_label(pe_inst["display_name"], 14)
                grid.addWidget(label, row, 1)
                self.instrument_labels[pe_inst["instrument_key"]] = label
                self.option_keys.add(pe_inst["instrument_key"])
            row += 1

    def _format_label_text(
        self, display_name: str, data: dict, is_option: bool
    ):
        ltp = data.get("ltp") or 0
        change = data.get("change") or 0
        change_pct = data.get("change_percent") or 0
        arrow = "▲" if change >= 0 else "▼"
        color = "green" if change >= 0 else "red"

        parts = [
            f"{display_name}: ₹{ltp:,.2f}",
            f"{arrow} {change:+.2f} ({change_pct:+.2f}%)",
        ]

        if is_option:
            bid = data.get("bid")
            ask = data.get("ask")
            mid = data.get("mid")
            if mid is None and bid is not None and ask is not None:
                mid = round((bid + ask) / 2, 2)
            extras = []
            if bid is not None:
                extras.append(f"B ₹{bid:.2f}")
            if ask is not None:
                extras.append(f"A ₹{ask:.2f}")
            if mid is not None:
                extras.append(f"M ₹{mid:.2f}")
            oi = data.get("oi")
            if oi is not None:
                extras += [f"OI {int(oi)}"]
            if extras:
                parts.append(" | ".join(extras))

        return " | ".join(parts), color


if __name__ == "__main__":
    app = QApplication(sys.argv)
    dashboard = TradingDashboard()
    dashboard.show()
    sys.exit(app.exec_())
