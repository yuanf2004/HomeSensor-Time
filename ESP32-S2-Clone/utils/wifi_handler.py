import network
import time
from utils.logger_config import setup_logger
from utils.config_handler import ConfigHandler
import ntptime

class WiFiConnectionError(Exception):
    """Custom exception for WiFi connection errors."""
    pass

class WiFiConfigError(Exception):
    """Custom exception for WiFi configuration errors."""
    pass

class WiFiHandler:
    _instance = None
    _initialized = False
    
    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self, debug_mode=False):
        """Initialize WiFi handler with configuration loading.
        
        Args:
            debug_mode (bool): Enable detailed debug logging
        """
        # Only initialize once
        if not self._initialized:
            self.logger = setup_logger('wifi_handler')
            self.config_handler = ConfigHandler()
            self.debug_mode = self.config_handler.get('debug_mode', False) if debug_mode is None else debug_mode
            self.wlan = network.WLAN(network.STA_IF)
            self.current_network = None
            self._initialized = True
        
        # Load WiFi networks from config
        try:
            self.wifi_networks = self.config_handler.get('wifi_networks', [])
            if not self.wifi_networks:
                raise WiFiConfigError("No WiFi networks configured")
        except Exception as e:
            self.logger.error(f"Failed to load WiFi configuration: {str(e)}")
            raise
    
    def initialize(self):
        """Try to connect to WiFi networks in order until one succeeds.
        
        Returns:
            bool: True if connection successful, False otherwise
        """
        try:
            # Activate WiFi if not already active
            if not self.wlan.active():
                self.wlan.active(True)
                # ESP32-S2 specific WiFi configuration - Station Mode
                self.wlan.config(txpower=20)  # Set to maximum transmit power
                self.wlan.config(pm=0xa11140)  # Disable power saving mode for better reliability
                time.sleep(2)  # Give hardware more time to initialize
            
            # Try each network in order (only enabled networks)
            for network in self.wifi_networks:
                # Skip disabled networks
                if not network.get('enabled', True):
                    self.logger.info(f"Skipping disabled network: {network['ssid']}")
                    continue
                
                ssid = network['ssid']
                password = network.get('password', '')
                
                self.logger.info(f"Attempting to connect to WiFi network: {ssid}")
                
                try:
                    self.wlan.connect(ssid, password)
                    
                    # Wait for connection with timeout
                    timeout = 3  # Increased timeout for better reliability
                    start_time = time.time()
                    
                    while (time.time() - start_time) < timeout:
                        status = self.wlan.status()
                        # Status codes for ESP32-S2:
                        # 1000: STAT_IDLE (no connection and no activity)
                        # 1001: STAT_CONNECTING (connecting in progress)
                        # 1010: STAT_GOT_IP (connection successful)
                        # -1: STAT_CONNECT_FAIL (connection failed)
                        # -2: STAT_NO_AP_FOUND (access point not found)
                        # -3: STAT_WRONG_PASSWORD (wrong password)
                        
                        if status == 1010:  # STAT_GOT_IP
                            self.current_network = network
                            ip = self.wlan.ifconfig()[0]
                            self.logger.info(f"Successfully connected to {ssid}! IP: {ip}")
                            return True
                        elif status == 1001:  # STAT_CONNECTING
                            time.sleep(1)
                            continue
                        elif status == -3:  # STAT_WRONG_PASSWORD
                            self.logger.error(f"Wrong password for {ssid}")
                            break
                        elif status == -2:  # STAT_NO_AP_FOUND
                            self.logger.error(f"Network {ssid} not found")
                            break
                        elif status == -1:  # STAT_CONNECT_FAIL
                            self.logger.error(f"Connection failed to {ssid} (status: {status})")
                            # Add more detailed error information
                            try:
                                error_code = self.wlan.status('error')
                                self.logger.error(f"Detailed error code: 0x{error_code:04x}")
                            except:
                                pass
                            break
                        time.sleep(1)
                    
                    if (time.time() - start_time) >= timeout:
                        self.logger.warning(f"Connection timeout for {ssid}")
                    
                    # Cleanup failed connection attempt
                    try:
                        self.wlan.disconnect()
                    except:
                        pass
                    time.sleep(1)
                    
                except Exception as e:
                    self.logger.error(f"Failed to connect to {ssid}: {str(e)}")
                    # Cleanup failed connection attempt
                    try:
                        self.wlan.disconnect()
                    except:
                        pass
                    time.sleep(1)
                    continue
            
            self.logger.error("Failed to connect to any configured WiFi networks")
            return False
                
        except Exception as e:
            self.logger.error(f"Error during WiFi initialization: {str(e)}")
            return False
    
    def is_connected(self):
        """Check if WiFi is currently connected.
        
        Returns:
            bool: True if connected, False otherwise
        """
        try:
            return bool(self.wlan and self.wlan.active() and self.wlan.isconnected())
        except Exception as e:
            self.logger.error(f"Error checking connection status: {str(e)}")
            return False
    
    def get_ip_address(self):
        """Get the current IP address if connected.
        
        Returns:
            str or None: IP address if connected, None otherwise
        """
        try:
            if self.is_connected():
                return self.wlan.ifconfig()[0]
        except Exception as e:
            self.logger.error(f"Error getting IP address: {str(e)}")
        return None
    
    def get_current_network(self):
        """Get information about the currently connected network.
        
        Returns:
            dict or None: Network information if connected, None otherwise
        """
        try:
            if self.is_connected() and self.current_network:
                return {
                    'ssid': self.current_network['ssid'],
                    'ip_address': self.get_ip_address()
                }
        except Exception as e:
            self.logger.error(f"Error getting network information: {str(e)}")
        return None
    
    def reconnect(self):
        """Attempt to reconnect to WiFi networks.
        
        Returns:
            bool: True if reconnection successful, False otherwise
        """
        try:
            if self.is_connected():
                self.wlan.disconnect()
                time.sleep(1)
            
            return self.initialize()
            
        except Exception as e:
            self.logger.error(f"Error during reconnection: {str(e)}")
            return False
        
    def sync_time(self, tz_offset_hours=0):
        """Sync system time via NTP after WiFi connection.
    
        Args:
            tz_offset_hours (int): Offset from UTC in hours (e.g., -5 for EST)
        Returns:
            tuple: Local time tuple (year, month, day, hour, minute, second, weekday, yearday)
        """
        try:
            if not self.is_connected():
                self.logger.warning("Cannot sync time: not connected to WiFi")
                return None

            self.logger.info("Syncing time from NTP...")
            ntptime.host = "pool.ntp.org"
            ntptime.settime()  # sets the RTC to UTC

            # Apply timezone offset manually
            t = time.localtime(time.time() + tz_offset_hours * 3600)
            self.logger.info(f"Time synced successfully: {t}")
            return t

        except Exception as e:
            self.logger.error(f"Failed to sync NTP time: {str(e)}")
            return None