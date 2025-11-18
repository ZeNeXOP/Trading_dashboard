import upstox_client
import json
import threading
from config import ACCESS_TOKEN
from market_data_manager import MarketDataManager


class WebSocketManager:
    """
    Manages WebSocket connection in a background thread
    """
    def __init__(self, data_manager):
        self.data_manager = data_manager
        self.streamer = None
        self.thread = None
        self.running = False
    
    def on_message(self, message):
        """
        Called when we receive market data.
        Parse the correct structure from Upstox.
        """
        # Print raw message for debugging
        print(f"📦 Received message type: {type(message)}")
        print(f"📦 Message keys: {message.keys() if isinstance(message, dict) else 'Not a dict'}")
        
        # Upstox sends data in 'feeds' key
        if isinstance(message, dict) and 'feeds' in message:
            feeds = message['feeds']
            
            # Now iterate through the feeds
            for instrument_key, data in feeds.items():
                print(f"✓ Processing: {instrument_key}")
                
                # Extract the relevant data
                market_data = {}
                
                if 'ltpc' in data:
                    ltpc = data['ltpc']
                    ltp = ltpc.get('ltp', 0)
                    cp = ltpc.get('cp', 0)
                    
                    market_data = {
                        'ltp': ltp,
                        'close': cp,
                        'change': ltp - cp,
                        'change_percent': ((ltp - cp) / cp * 100) if cp != 0 else 0
                    }
                    print(f"  LTP: {ltp}, Close: {cp}")
                
                elif 'ff' in data:
                    # Full feed format
                    ff = data['ff']
                    market_price = ff.get('marketFF', {}).get('ltpc', {})
                    ltp = market_price.get('ltp', 0)
                    cp = market_price.get('cp', 0)
                    
                    market_data = {
                        'ltp': ltp,
                        'close': cp,
                        'change': ltp - cp,
                        'change_percent': ((ltp - cp) / cp * 100) if cp != 0 else 0
                    }
                
                # UPDATE the shared data manager
                if market_data:
                    self.data_manager.update_data(instrument_key, market_data)
                    print(f"✓ Updated data for {instrument_key}")
        
        else:
            # If structure is different, print for debugging
            print(f"⚠ Unexpected message structure: {message}")
    
    def on_error(self, error):
        """Handle errors"""
        print(f"❌ WebSocket Error: {error}")
        self.data_manager.set_connected(False)
    
    def on_close(self, close_status_code, close_msg):
        """Handle connection close"""
        print(f"✗ WebSocket closed: {close_msg}")
        self.data_manager.set_connected(False)
    
    def start(self, instrument_keys, mode="ltpc"):
        """
        Start WebSocket in a background thread
        """
        def run_websocket():
            try:
                configuration = upstox_client.Configuration()
                configuration.access_token = ACCESS_TOKEN
                
                self.streamer = upstox_client.MarketDataStreamerV3(
                    upstox_client.ApiClient(configuration),
                    instrument_keys,
                    mode
                )
                
                self.streamer.on("message", self.on_message)
                self.streamer.on("error", self.on_error)
                self.streamer.on("close", self.on_close)
                
                print("✓ WebSocket thread started")
                self.data_manager.set_connected(True)
                self.running = True
                
                # This blocks and keeps receiving data
                self.streamer.connect()
                
            except Exception as e:
                print(f"❌ WebSocket failed: {e}")
                self.data_manager.set_connected(False)
        
        # Start in background thread
        self.thread = threading.Thread(target=run_websocket, daemon=True)
        self.thread.start()
    
    def stop(self):
        """Stop the WebSocket connection"""
        self.running = False
        if self.streamer:
            self.streamer.disconnect()