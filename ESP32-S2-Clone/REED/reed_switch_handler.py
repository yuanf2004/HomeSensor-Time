from machine import Pin
from utils.logger_config import setup_logger

class ReedSwitchHandler:
    def __init__(self, config, debug_mode=False):
        self.logger = setup_logger('reed_switch')
        self.debug_mode = debug_mode
        
        # Get pin from config
        pin_config = config.get('pin_config', {})
        self.pin_number = pin_config.get('reed_switch_pin', 14)
        
        # Initialize the pin with pull-up (reed switch connects to ground)
        self.pin = Pin(self.pin_number, Pin.IN, Pin.PULL_UP)
        self.last_state = self.pin.value()
        
        self.logger.info(f"Reed switch initialized on pin {self.pin_number}")
        
    def check_state(self):
        """Check if the reed switch state has changed from 0 to 1 (closed to open)."""
        current_state = self.pin.value()
        
        # Only trigger when state changes from 0 to 1 (closed to open)
        if current_state != self.last_state and self.last_state == 0 and current_state == 1:
            self.logger.debug("Reed switch changed from CLOSED to OPEN")
            self.last_state = current_state
            
            return True, {
                'pin': self.pin_number,
                'state': 'OPEN'
            }
        
        # Update last state but don't trigger for other changes
        self.last_state = current_state
        return False, None
        
    def cleanup(self):
        """Clean up resources."""
        # Nothing to clean up for a simple pin
        pass