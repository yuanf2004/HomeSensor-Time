from machine import Pin, PWM
from time import sleep
from utils.logger_config import setup_logger
from utils.config_handler import ConfigHandler

# Note frequencies (Hz)
NOTES = {
    'C4': 262, 'D4': 294, 'E4': 330, 'F4': 349,
    'G4': 392, 'A4': 440, 'B4': 494,
    'C5': 523, 'D5': 587, 'E5': 659, 'F5': 698,
    'G5': 784, 'A5': 880, 'B5': 988
}

# "Mary Had a Little Lamb" melody
MELODY = [
    'E4', 'D4', 'C4', 'D4', 'E4', 'E4', 'E4',
    'D4', 'D4', 'D4', 'E4', 'G4', 'G4'
]

# Corresponding note durations (relative)
DURATIONS = [0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 1,
              0.5, 0.5, 1, 0.5, 0.5, 1]

# Base tempo (seconds per beat)
TEMPO = 0.35

class SpeakerHandler:
    def __init__(self, debug_mode=None):
        """Initialize the speaker handler with PWM control."""
        self.logger = setup_logger('speaker_handler')
        self.config_handler = ConfigHandler()
        self.debug_mode = self.config_handler.get('debug_mode', False) if debug_mode is None else debug_mode
        
        try:
            # Get configurations
            pin_config = self.config_handler.get('pin_config', {})
            speaker_config = self.config_handler.get('speaker_config', {})
            
            # Initialize speaker pin
            self.speaker_pin = pin_config.get('speaker_pin')
            if self.speaker_pin is None:
                raise ValueError("Speaker pin not configured")
            self.pwm = PWM(Pin(self.speaker_pin))
            
            # Set speaker configuration
            self.enabled = speaker_config.get('enabled', False)
            self.frequency = speaker_config.get('frequency', 2000)
            self.duty_cycle = speaker_config.get('duty_cycle', 512)
            
            # Configure PWM
            self.pwm.freq(self.frequency)
            self.pwm.duty(0)  # Start with PWM off
            
            self.logger.info(f"Speaker handler initialized on pin {self.speaker_pin}")
            if self.debug_mode:
                self.logger.debug(f"Speaker config: freq={self.frequency}Hz, duty={self.duty_cycle}")
                
        except Exception as e:
            self.logger.error(f"Failed to initialize speaker handler: {str(e)}")
            raise
    
    def play_tone(self, freq, duration):
        """Play a single tone with gentle fade in/out."""
        if freq == 0:
            self.pwm.duty(0)
            sleep(duration)
            return

        self.pwm.freq(freq)
        self.pwm.duty(200)  # Softer tone (out of 1023)
        sleep(duration * 0.9)  # Play most of the note
        self.pwm.duty(0)         # Small rest before next note
        sleep(duration * 0.1)
    
    def play_melody(self):
        """Play the 'Mary Had a Little Lamb' melody."""
        try:
            self.logger.debug("Playing melody...")
            for note, length in zip(MELODY, DURATIONS):
                freq = NOTES.get(note, 0)
                self.play_tone(freq, length * TEMPO)
            self.pwm.duty(0)
            self.logger.debug("Melody completed")
        except Exception as e:
            self.logger.error(f"Error playing melody: {str(e)}")
            
    def set_alarm_state(self, state):
        """
        Set the alarm state to on or off.
        
        Args:
            state (bool): True to turn on alarm (plays melody), False to turn it off
        """
        try:
            if not self.enabled:
                self.logger.debug("Speaker is disabled in config, ignoring state change")
                return
                
            if state:
                self.logger.debug("Turning speaker ON - playing melody")
                self.play_melody()
            else:
                self.logger.debug("Turning speaker OFF")
                self.pwm.duty(0)
                
        except Exception as e:
            self.logger.error(f"Error setting alarm state: {str(e)}")
            
    def cleanup(self):
        """Clean up PWM resources."""
        try:
            self.logger.debug("Cleaning up speaker handler...")
            self.pwm.duty(0)  # Turn off PWM
            self.pwm.deinit()  # Deinitialize PWM
            self.logger.info("Speaker handler cleanup completed")
        except Exception as e:
            self.logger.error(f"Error during speaker cleanup: {str(e)}")
