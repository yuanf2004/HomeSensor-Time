from machine import I2C, Pin
import math
import time
from LIS3DH.lis3dh import LIS3DH, DATARATE_POWERDOWN, DATARATE_50, DATARANGE_2, DATARANGE_4, DATARANGE_8, DATARANGE_16
from utils.logger_config import setup_logger

class AccelerometerHandler:
    def __init__(self, config, debug_mode=False, defer_calibration=False):
        self.logger = setup_logger('accelerometer')
        self.debug_mode = debug_mode
        
        # Get accelerometer config
        accelerometer_config = config.get('accelerometer_config', {})
        
        # EMA motion detection constants - check config or use defaults
        self.CALIBRATION_TIME = accelerometer_config.get('calibration_time', 3)  # seconds
        self.EMA_ALPHA = accelerometer_config.get('ema_alpha', 0.03)  # smoothing factor
        self.MOTION_THRESHOLD_G = accelerometer_config.get('motion_threshold_g', 0.06)  # g-units
        
        # Get I2C pin configuration from config or use defaults
        self.scl_pin = accelerometer_config.get('scl_pin', 9)  # Default to pin 9
        self.sda_pin = accelerometer_config.get('sda_pin', 8)  # Default to pin 8
        
        # EMA state variables
        self.ema_magnitude = None
        self.calibrated = False
        
        try:
            # Initialize I2C with configured pins
            self.i2c = I2C(0, scl=Pin(self.scl_pin), sda=Pin(self.sda_pin), freq=100000)
            self.logger.info(f"Initializing I2C on ESP32-S2 Feather (SCL={self.scl_pin}, SDA={self.sda_pin})")
            
            # Scan for I2C devices
            devices = self.i2c.scan()
            self.logger.info(f"Found I2C devices at addresses: {[hex(x) for x in devices]}")
            
            if not (0x18 in devices or 0x19 in devices):
                self.logger.error("LIS3DH not found on I2C bus. Check if FeatherWing is properly seated.")
                raise RuntimeError("LIS3DH not detected on I2C bus")
            # Try both possible I2C addresses for LIS3DH
            try:
                self.sensor = LIS3DH(self.i2c, address=0x18)  # Try default address
            except (OSError, RuntimeError) as e:
                self.logger.warning(f"Failed to initialize LIS3DH at address 0x18: {str(e)}")
                try:
                    self.sensor = LIS3DH(self.i2c, address=0x19)  # Try alternate address
                except (OSError, RuntimeError) as e:
                    self.logger.error("Failed to initialize LIS3DH on both addresses")
                    raise RuntimeError("Could not initialize LIS3DH on either address") from e
                    
            # Map range value to proper constant
            range_map = {
                2: DATARANGE_2,
                4: DATARANGE_4,
                8: DATARANGE_8,
                16: DATARANGE_16
            }
            accelerometer_config = config.get('accelerometer_config', {})
            accel_range = accelerometer_config.get('range', 2)
            self.sensor.data_range = range_map.get(accel_range, DATARANGE_2)
            
            # Set data rate (default to 50Hz)
            self.sensor.data_rate = DATARATE_50
            self.logger.info("Accelerometer initialized successfully")
            
            # Perform EMA calibration (unless deferred)
            if not defer_calibration:
                self._calibrate_ema()
            else:
                self.logger.info("Accelerometer calibration deferred - will calibrate later")
            
        except Exception as e:
            self.logger.error(f"Failed to initialize accelerometer: {str(e)}")
            raise
    
    def _calibrate_ema(self):
        """Calibrate the EMA baseline by reading the sensor for CALIBRATION_TIME seconds.
        
        This establishes the baseline magnitude that will be used for motion detection.
        The sensor should be stationary during calibration.
        """
        self.logger.info(f"Starting EMA calibration for {self.CALIBRATION_TIME} seconds...")
        self.logger.info("Keep the sensor stationary during calibration.")
        
        start_time = time.ticks_ms()
        sample_count = 0
        
        while time.ticks_diff(time.ticks_ms(), start_time) < self.CALIBRATION_TIME * 1000:
            try:
                x, y, z = self.sensor.acceleration
                # Calculate magnitude in g-units
                mag = math.sqrt(x*x + y*y + z*z) / 9.80665
                
                # Update EMA
                if self.ema_magnitude is None:
                    self.ema_magnitude = mag
                else:
                    self.ema_magnitude = (1 - self.EMA_ALPHA) * self.ema_magnitude + self.EMA_ALPHA * mag
                
                sample_count += 1
                time.sleep(0.1)  # Sample at 10 Hz during calibration
                
            except Exception as e:
                self.logger.warning(f"Error during calibration sample: {str(e)}")
                time.sleep(0.1)
        
        self.calibrated = True
        self.logger.info(f"Calibration complete. Baseline magnitude: {self.ema_magnitude:.3f} g ({sample_count} samples)")
        
    def read_acceleration(self):
        """Read acceleration data from the sensor with EMA-based motion detection.
        
        Returns:
            dict: Dictionary containing:
                - x, y, z: acceleration values in m/s²
                - magnitude: current magnitude in g-units
                - delta: difference from EMA baseline in g-units
                - motion_detected: boolean indicating if motion exceeds threshold
            Returns None if there was an error reading the sensor.
        """
        try:
            x, y, z = self.sensor.acceleration  # Values already in m/s²
            
            # Calculate magnitude in g-units
            mag = math.sqrt(x*x + y*y + z*z) / 9.80665
            
            # Update EMA baseline
            if self.ema_magnitude is None:
                self.ema_magnitude = mag
            else:
                self.ema_magnitude = (1 - self.EMA_ALPHA) * self.ema_magnitude + self.EMA_ALPHA * mag
            
            # Calculate delta from baseline
            delta = mag - self.ema_magnitude
            
            # Debug output
            if self.debug_mode:
                self.logger.debug(f"EMA: {self.ema_magnitude:.4f} g, Current: {mag:.4f} g, Delta: {delta:.4f} g")
            
            # Detect motion
            motion_detected = abs(delta) > self.MOTION_THRESHOLD_G
            
            return {
                'x': x,
                'y': y,
                'z': z,
                'magnitude': mag,
                'delta': delta,
                'motion_detected': motion_detected
            }
        except Exception as e:
            self.logger.error(f"Error reading accelerometer: {str(e)}")
            return None
        
    def cleanup(self):
        """Clean up resources by powering down the accelerometer."""
        try:
            # Set to power down mode to save power
            self.sensor.data_rate = DATARATE_POWERDOWN
            self.logger.debug("Accelerometer powered down")
        except Exception as e:
            self.logger.warning(f"Failed to power down accelerometer: {str(e)}")
            pass