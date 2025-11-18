from threading import Lock
from datetime import datetime

class MarketDataManager:
    """
    Thread-safe storage for market data.
    WebSocket writes to it, Dashboard reads from it.
    """
    def __init__(self):
        self.lock = Lock()  # Ensures thread safety
        self.data = {}      # Stores latest price data
        self.last_update = None
        self.connected = False
    
    def update_data(self, instrument_key, market_data):
        """Called by WebSocket to update data"""
        with self.lock:  # Lock prevents race conditions
            self.data[instrument_key] = market_data
            self.last_update = datetime.now()
            self.connected = True
    
    def get_data(self, instrument_key):
        """Called by Dashboard to read data"""
        with self.lock:
            return self.data.get(instrument_key, {})
    
    def get_all_data(self):
        """Get all current market data"""
        with self.lock:
            return self.data.copy()
    
    def set_connected(self, status):
        """Update connection status"""
        with self.lock:
            self.connected = status
    
    def is_connected(self):
        """Check if WebSocket is connected"""
        with self.lock:
            return self.connected