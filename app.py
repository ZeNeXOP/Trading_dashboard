import sys
from PyQt5.QtWidgets import (QApplication, QMainWindow, QLabel, QVBoxLayout, 
                             QWidget, QPushButton, QHBoxLayout, QGroupBox)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont
from market_data_manager import MarketDataManager
from websocket_manager import WebSocketManager
from dashboard_config import (
    get_enabled_instruments, get_all_groups, get_instrument_config
)

class TradingDashboard(QMainWindow):
    def __init__(self):
        super().__init__()
        
        # Step 1: Create shared data manager
        self.data_manager = MarketDataManager()
        
        # Step 2: Create WebSocket manager
        self.ws_manager = WebSocketManager(self.data_manager)
        
        # Window settings
        self.setWindowTitle("Hybrid Trading Dashboard")
        self.setGeometry(100, 100, 900, 600)
        
        # Create central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout()
        central_widget.setLayout(main_layout)
        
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
        # Dictionary to store label widgets by instrument_key
        self.instrument_labels = {}
        
        # Create UI groups dynamically based on config
        instrument_groups = get_all_groups()
        for group_name, group_data in instrument_groups.items():
            # Create a group box for each instrument group
            group_box = QGroupBox(group_data["title"])
            group_layout = QVBoxLayout()
            group_box.setLayout(group_layout)
            
            # Create labels for each enabled instrument in this group
            for instrument in group_data["instruments"]:
                if instrument.get("enabled", True):
                    instrument_key = instrument["instrument_key"]
                    display_name = instrument.get("display_name", instrument_key)
                    font_size = instrument.get("font_size", 16)
                    
                    # Create label
                    label = QLabel(f"{display_name}: Loading...")
                    label.setFont(QFont("Arial", font_size, QFont.Bold))
                    group_layout.addWidget(label)
                    
                    # Store reference for updates
                    self.instrument_labels[instrument_key] = label
            
            # Add group to main layout
            if group_layout.count() > 0:  # Only add if group has enabled instruments
                main_layout.addWidget(group_box)
        
        # ===== DEBUG CONSOLE =====
        debug_group = QGroupBox("Debug Info")
        debug_layout = QVBoxLayout()
        debug_group.setLayout(debug_layout)
        
        self.debug_label = QLabel("Waiting for data...")
        self.debug_label.setFont(QFont("Courier", 10))
        self.debug_label.setWordWrap(True)
        debug_layout.addWidget(self.debug_label)
        
        main_layout.addWidget(debug_group)
        
        # ===== CONTROLS =====
        controls_layout = QHBoxLayout()
        
        # Exit Button
        exit_btn = QPushButton("Exit")
        exit_btn.setFont(QFont("Arial", 12))
        exit_btn.setStyleSheet("background-color: #ff4444; color: white; padding: 10px;")
        exit_btn.clicked.connect(self.close_application)
        controls_layout.addWidget(exit_btn)
        
        main_layout.addLayout(controls_layout)
        main_layout.addStretch()
        
        # Step 3: Start WebSocket in background
        self.start_websocket()
        
        # Step 4: Setup timer to refresh UI every 100ms
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_ui)
        self.timer.start(100)  # Update every 100ms
    
    def start_websocket(self):
        """Start WebSocket connection in background - uses config"""
        instruments = get_enabled_instruments()
        count = len(instruments)
        print(f"📡 Subscribing to {count} instruments: {instruments}")
        self.ws_manager.start(instruments, mode="ltpc")
    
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
        
        # DEBUG: Show all available data
        all_data = self.data_manager.get_all_data()
        debug_text = f"Available instruments: {list(all_data.keys())}\n"
        debug_text += f"Last update: {self.data_manager.last_update}\n"
        debug_text += f"Data: {all_data}"
        self.debug_label.setText(debug_text)
        
        # Dynamically update all instrument labels
        for instrument_key, label in self.instrument_labels.items():
            instrument_data = self.data_manager.get_data(instrument_key)
            
            if instrument_data:
                # Get display config for this instrument
                config = get_instrument_config(instrument_key)
                if config:
                    display_name = config.get("display_name", instrument_key)
                else:
                    display_name = instrument_key
                
                # Extract data
                ltp = instrument_data.get('ltp', 0)
                change = instrument_data.get('change', 0)
                change_pct = instrument_data.get('change_percent', 0)
                
                # Format display
                color = "green" if change >= 0 else "red"
                symbol = "▲" if change >= 0 else "▼"
                
                # Update label
                label.setText(
                    f"{display_name}: ₹{ltp:.2f}  {symbol} {change:+.2f} ({change_pct:+.2f}%)"
                )
                label.setStyleSheet(f"color: {color};")
            else:
                # No data yet - show loading state
                config = get_instrument_config(instrument_key)
                if config:
                    display_name = config.get("display_name", instrument_key)
                else:
                    display_name = instrument_key
                label.setText(f"{display_name}: Loading...")
                label.setStyleSheet("color: gray;")
    
    def close_application(self):
        """Clean exit - stop WebSocket and close window"""
        print("Shutting down...")
        self.ws_manager.stop()
        self.close()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    dashboard = TradingDashboard()
    dashboard.show()
    sys.exit(app.exec_())
