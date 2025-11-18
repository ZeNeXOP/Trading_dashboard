import sys
from pathlib import Path

from PyQt5.QtWidgets import (
    QApplication,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont

from config import CSV_OUTPUT_DIR, DEFAULT_INDEX, INDEX_DEFINITIONS
from data_ingestion import DataIngestion
from instrument_manager import InstrumentManager
from market_data_manager import MarketDataManager
from websocket_manager import WebSocketManager

TAB_CONFIG = [("option_chain", "Option Chain")]
OPTION_DISPLAY_WINDOW = 2


class TradingDashboard(QMainWindow):
    def __init__(self):
        super().__init__()

        self.indices = INDEX_DEFINITIONS or {}
        if not self.indices:
            raise RuntimeError("config.INDEX_DEFINITIONS is empty")

        if DEFAULT_INDEX in self.indices:
            self.current_index_id = DEFAULT_INDEX
        else:
            self.current_index_id = next(iter(self.indices.keys()))

        self.active_index_meta = None
        self.current_tab = TAB_CONFIG[0][0]
        self.sidebar_buttons = {}
        self.nav_buttons = {}
        self.tab_pages = {}

        self.instrument_labels = {}
        self.option_keys = set()
        self.option_universe = []

        self.data_manager = None
        self.data_ingestion = None
        self.spot_ws_manager = None
        self.option_ws_manager = None

        self.history_mode = False

        self.setWindowTitle("Hybrid Trading Dashboard")
        self.setGeometry(100, 100, 1100, 650)

        self._build_ui()

        self.timer = QTimer()
        self.timer.timeout.connect(self.update_ui)
        self.timer.start(100)

        self._initialize_index_state()

    # ------------------------------------------------------------------
    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)

        root_layout = QHBoxLayout()
        root_layout.setContentsMargins(0, 0, 0, 0)
        root.setLayout(root_layout)

        self.sidebar_widget = QWidget()
        self.sidebar_layout = QVBoxLayout()
        self.sidebar_layout.setContentsMargins(12, 12, 12, 12)
        self.sidebar_widget.setLayout(self.sidebar_layout)
        root_layout.addWidget(self.sidebar_widget, 0)
        self._build_sidebar()

        self.content_widget = QWidget()
        self.content_layout = QVBoxLayout()
        self.content_layout.setContentsMargins(12, 12, 12, 12)
        self.content_widget.setLayout(self.content_layout)
        root_layout.addWidget(self.content_widget, 1)
        self._build_content_area()

    def _build_sidebar(self):
        title = QLabel("Views")
        title.setFont(QFont("Arial", 14, QFont.Bold))
        self.sidebar_layout.addWidget(title)

        for tab_id, label in TAB_CONFIG:
            button = QPushButton(label)
            button.setCheckable(True)
            button.setMinimumHeight(40)
            button.clicked.connect(
                lambda checked, tab=tab_id: self.change_tab(tab)
            )
            self.sidebar_layout.addWidget(button)
            self.sidebar_buttons[tab_id] = button

        if self.sidebar_buttons:
            self.sidebar_buttons[self.current_tab].setChecked(True)

        self.sidebar_layout.addStretch()

    def _build_content_area(self):
        header = QLabel("Live Trading Dashboard")
        header.setFont(QFont("Arial", 24, QFont.Bold))
        header.setAlignment(Qt.AlignLeft)
        self.content_layout.addWidget(header)

        self.nav_container = QWidget()
        self.nav_layout = QHBoxLayout()
        self.nav_layout.setContentsMargins(0, 0, 0, 0)
        self.nav_container.setLayout(self.nav_layout)
        self.content_layout.addWidget(self.nav_container)
        self._build_navbar()

        self.index_price_label = QLabel("Index: Loading...")
        self.index_price_label.setFont(QFont("Arial", 20, QFont.Bold))
        self.index_price_label.setAlignment(Qt.AlignLeft)
        self.content_layout.addWidget(self.index_price_label)

        self.status_label = QLabel("Status: Connecting...")
        self.status_label.setFont(QFont("Arial", 12))
        self.status_label.setAlignment(Qt.AlignLeft)
        self.status_label.setStyleSheet("color: orange;")
        self.content_layout.addWidget(self.status_label)

        self.tab_stack = QStackedWidget()
        self._build_tabs()
        self.content_layout.addWidget(self.tab_stack, 1)

        controls_layout = QHBoxLayout()
        self.history_btn = QPushButton("Show History (last 120m)")
        self.history_btn.setCheckable(True)
        self.history_btn.toggled.connect(self.toggle_history_mode)
        controls_layout.addWidget(self.history_btn)

        controls_layout.addStretch()

        exit_btn = QPushButton("Exit")
        exit_btn.setFont(QFont("Arial", 12))
        exit_btn.setStyleSheet("background-color: #ff4444; color: white;")
        exit_btn.clicked.connect(self.close_application)
        controls_layout.addWidget(exit_btn)

        self.content_layout.addLayout(controls_layout)

    def _build_navbar(self):
        for index_id, meta in self.indices.items():
            button = QPushButton(meta["display_name"])
            button.setCheckable(True)
            button.clicked.connect(
                lambda checked, idx=index_id: self.change_index(idx)
            )
            self.nav_layout.addWidget(button)
            self.nav_buttons[index_id] = button

        self.nav_layout.addStretch()
        self._update_nav_state()

    def _build_tabs(self):
        option_chain_page = self._create_option_chain_page()
        self.tab_pages["option_chain"] = option_chain_page
        self.tab_stack.addWidget(option_chain_page)
        self.tab_stack.setCurrentWidget(option_chain_page)

    def _create_option_chain_page(self):
        page = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 10, 0, 0)
        page.setLayout(layout)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)

        scroll_body = QWidget()
        scroll_layout = QVBoxLayout()
        scroll_body.setLayout(scroll_layout)
        scroll_area.setWidget(scroll_body)

        self.option_grid_layout = QGridLayout()
        self.option_grid_layout.setHorizontalSpacing(40)
        self.option_grid_layout.setVerticalSpacing(8)
        scroll_layout.addLayout(self.option_grid_layout)
        scroll_layout.addStretch()

        layout.addWidget(scroll_area)
        return page

    # ------------------------------------------------------------------
    def change_tab(self, tab_id: str):
        if tab_id == self.current_tab:
            return
        self.current_tab = tab_id
        widget = self.tab_pages.get(tab_id)
        if widget:
            self.tab_stack.setCurrentWidget(widget)

        for key, button in self.sidebar_buttons.items():
            button.setChecked(key == tab_id)

    def change_index(self, index_id: str):
        if index_id == self.current_index_id or index_id not in self.indices:
            return
        self.current_index_id = index_id
        self._initialize_index_state()

    def _initialize_index_state(self):
        self._stop_streams()

        index_meta = self.indices[self.current_index_id]
        self.active_index_meta = index_meta

        self.instrument_labels = {}
        self.option_keys = set()

        self.index_price_label.setText(
            f"{index_meta['display_name']}: Loading..."
        )
        self.instrument_labels[index_meta["instrument_key"]] = (
            self.index_price_label
        )

        self.data_manager = MarketDataManager()

        slug = index_meta.get("slug", self.current_index_id)
        csv_dir = Path(CSV_OUTPUT_DIR) / slug
        csv_dir.mkdir(parents=True, exist_ok=True)

        self.data_ingestion = DataIngestion(
            spot_instrument_key=index_meta["instrument_key"],
            csv_dir=str(csv_dir),
        )

        universe = self._discover_universe(index_meta)
        self.option_universe = universe.get("options", [])
        atm = universe.get("atm")

        self.data_ingestion.register_options(self.option_universe)

        display_options = self._slice_option_window(
            self.option_universe, atm, window=OPTION_DISPLAY_WINDOW
        )
        self._render_option_chain(display_options)

        self._update_nav_state()
        self._start_streams()

    def _discover_universe(self, index_meta: dict) -> dict:
        manager = InstrumentManager(
            instrument_key=index_meta["instrument_key"],
            strike_range=index_meta.get("strike_range", 20),
            strike_step=index_meta.get("strike_step", 50),
        )
        try:
            return manager.build_universe()
        except Exception as exc:  # pylint: disable=broad-except
            print(
                "[WARN] Failed to discover universe for "
                f"{index_meta['display_name']}: {exc}"
            )
            return {"options": [], "atm": None}

    # ------------------------------------------------------------------
    def _render_option_chain(self, instruments):
        self._clear_layout(self.option_grid_layout)

        if not instruments:
            placeholder = QLabel("No option data available for this index.")
            placeholder.setAlignment(Qt.AlignCenter)
            placeholder.setStyleSheet("color: gray;")
            self.option_grid_layout.addWidget(placeholder, 0, 0, 1, 2)
            return

        strikes = {}
        for instrument in instruments:
            strike = instrument.get("strike")
            option_type = instrument.get("option_type")
            if strike is None or option_type is None:
                continue
            strikes.setdefault(strike, {})[option_type] = instrument

        row = 0
        for strike in sorted(strikes.keys()):
            ce_inst = strikes[strike].get("CE")
            pe_inst = strikes[strike].get("PE")

            if ce_inst:
                label = self._create_label(ce_inst["display_name"], 14)
                self.option_grid_layout.addWidget(label, row, 0)
                self.instrument_labels[ce_inst["instrument_key"]] = label
                self.option_keys.add(ce_inst["instrument_key"])
            if pe_inst:
                label = self._create_label(pe_inst["display_name"], 14)
                self.option_grid_layout.addWidget(label, row, 1)
                self.instrument_labels[pe_inst["instrument_key"]] = label
                self.option_keys.add(pe_inst["instrument_key"])
            row += 1

    @staticmethod
    def _slice_option_window(instruments, atm, window=2):
        if not instruments:
            return []

        strikes = sorted(
            {
                inst.get("strike")
                for inst in instruments
                if inst.get("strike") is not None
            }
        )
        if not strikes:
            return instruments

        if atm is None:
            center_index = len(strikes) // 2
        else:
            center_index = min(
                range(len(strikes)), key=lambda idx: abs(strikes[idx] - atm)
            )

        start = max(0, center_index - window)
        end = min(len(strikes) - 1, center_index + window)
        selected_strikes = set(strikes[start:end + 1])

        filtered = [
            inst
            for inst in instruments
            if inst.get("strike") in selected_strikes
        ]
        filtered.sort(
            key=lambda inst: (inst.get("strike"), inst.get("option_type"))
        )
        return filtered

    # ------------------------------------------------------------------
    def _start_streams(self):
        if not self.active_index_meta:
            return

        spot_key = self.active_index_meta["instrument_key"]
        option_keys = [
            inst["instrument_key"]
            for inst in self.option_universe
            if inst.get("instrument_key")
        ]

        self.spot_ws_manager = WebSocketManager(
            self.data_manager, ingestion_handler=self.data_ingestion
        )
        self.spot_ws_manager.start([spot_key], mode="ltpc")

        if option_keys:
            self.option_ws_manager = WebSocketManager(
                self.data_manager, ingestion_handler=self.data_ingestion
            )
            self.option_ws_manager.start(option_keys, mode="full")
        else:
            self.option_ws_manager = None

    def _stop_streams(self):
        if self.spot_ws_manager:
            self.spot_ws_manager.stop()
            self.spot_ws_manager = None
        if self.option_ws_manager:
            self.option_ws_manager.stop()
            self.option_ws_manager = None

    def _update_nav_state(self):
        for index_id, button in self.nav_buttons.items():
            button.setChecked(index_id == self.current_index_id)

    # ------------------------------------------------------------------
    def update_ui(self):
        connected = False
        if self.data_manager:
            connected = self.data_manager.is_connected()
        if connected:
            self.status_label.setText("Status: Connected")
            self.status_label.setStyleSheet("color: green;")
        else:
            self.status_label.setText("Status: Disconnected")
            self.status_label.setStyleSheet("color: red;")

        for instrument_key, label in self.instrument_labels.items():
            instrument_data = self._get_display_data(instrument_key)
            display_name = self._get_display_name(instrument_key)

            if instrument_data:
                text, color = self._format_label_text(
                    display_name,
                    instrument_data,
                    instrument_key in self.option_keys,
                )
                label.setText(text)
                label.setStyleSheet(f"color: {color};")
            else:
                label.setText(f"{display_name}: Loading...")
                label.setStyleSheet("color: gray;")

    def _get_display_name(self, instrument_key: str) -> str:
        if (
            self.active_index_meta
            and instrument_key == self.active_index_meta["instrument_key"]
        ):
            return self.active_index_meta["display_name"]

        for option in self.option_universe:
            if option.get("instrument_key") == instrument_key:
                return option.get("display_name", instrument_key)
        return instrument_key

    def _get_display_data(self, instrument_key: str):
        if self.history_mode and self.data_ingestion:
            if (
                self.active_index_meta
                and instrument_key == self.active_index_meta["instrument_key"]
            ):
                return self.data_ingestion.get_latest_spot_snapshot()
            return self.data_ingestion.get_latest_option_snapshot(
                instrument_key
            )

        if self.data_manager:
            live_data = self.data_manager.get_data(instrument_key)
        else:
            live_data = None
        if live_data and live_data.get("ltp"):
            return live_data

        if self.data_ingestion:
            if (
                self.active_index_meta
                and instrument_key == self.active_index_meta["instrument_key"]
            ):
                snapshot = self.data_ingestion.get_latest_spot_snapshot()
            else:
                snapshot = self.data_ingestion.get_latest_option_snapshot(
                    instrument_key
                )
            if snapshot:
                return snapshot

        return live_data

    def toggle_history_mode(self, checked: bool):
        self.history_mode = checked
        if checked:
            self.history_btn.setText("Show Live Data")
        else:
            self.history_btn.setText("Show History (last 120m)")
        self.update_ui()

    def close_application(self):
        print("Shutting down...")
        self._stop_streams()
        self.close()

    # ------------------------------------------------------------------
    @staticmethod
    def _create_label(display_name: str, font_size: int) -> QLabel:
        label = QLabel(f"{display_name}: Loading...")
        label.setFont(QFont("Arial", font_size, QFont.Bold))
        return label

    @staticmethod
    def _clear_layout(layout):
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            child_layout = item.layout()
            if widget:
                widget.deleteLater()
            elif child_layout:
                TradingDashboard._clear_layout(child_layout)

    def _format_label_text(
        self, display_name: str, data: dict, is_option: bool
    ):
        ltp = data.get("ltp") or 0
        change = data.get("change") or 0
        change_pct = data.get("change_percent") or 0
        direction = "UP" if change >= 0 else "DOWN"
        color = "green" if change >= 0 else "red"

        parts = [
            f"{display_name}: INR {ltp:,.2f}",
            f"{direction} {change:+.2f} ({change_pct:+.2f}%)",
        ]

        if is_option:
            bid = data.get("bid")
            ask = data.get("ask")
            mid = data.get("mid")
            if mid is None and bid is not None and ask is not None:
                mid = round((bid + ask) / 2, 2)
            extras = []
            if bid is not None:
                extras.append(f"B INR {bid:.2f}")
            if ask is not None:
                extras.append(f"A INR {ask:.2f}")
            if mid is not None:
                extras.append(f"M INR {mid:.2f}")
            oi = data.get("oi")
            if oi is not None:
                extras.append(f"OI {int(oi)}")
            if extras:
                parts.append(" | ".join(extras))

        return " | ".join(parts), color


if __name__ == "__main__":
    app = QApplication(sys.argv)
    dashboard = TradingDashboard()
    dashboard.show()
    sys.exit(app.exec_())
