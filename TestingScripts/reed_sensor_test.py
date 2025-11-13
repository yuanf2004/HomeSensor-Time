from machine import Pin
import time
import json

def load_config():
    """Load configuration from configuration.json."""
    try:
        with open('configuration.json', 'r') as f:
            config = json.load(f)
        return config['pin_config']
    except Exception as e:
        print(f"Error loading configuration: {str(e)}")
        # Default pin if config fails
        return {'reed_switch_pin': 14}

def test_reed_sensor():
    print("\n=== Reed Sensor Test with LED ===")
    print("Press Ctrl+C to exit\n")
    
    try:
        # Load configuration
        config = load_config()
        pin_number = config['reed_switch_pin']
        
        # Initialize the pins
        sensor_pin = Pin(pin_number, Pin.IN, Pin.PULL_UP)
        led_pin = Pin(12, Pin.OUT)  # Initialize LED on pin 12
        
        print(f"Reed sensor initialized on pin {pin_number}")
        print(f"LED initialized on pin 12")
        print("\nMonitoring reed sensor state:")
        print("0 = CLOSED (magnet present) - LED ON")
        print("1 = OPEN (magnet away) - LED OFF")
        print("\nTime     | State  | Value | LED")
        print("-" * 45)
        
        while True:
            try:
                current_state = sensor_pin.value()
                # LED ON when reed switch is CLOSED (0), OFF when OPEN (1)
                led_pin.value(not current_state)  # Invert the state since 0=CLOSED=LED ON
                
                timestamp = time.localtime()
                time_str = "{:02d}:{:02d}:{:02d}".format(
                    timestamp[3],  # hours
                    timestamp[4],  # minutes
                    timestamp[5]   # seconds
                )
                
                state_str = "OPEN " if current_state else "CLOSED"
                print(f"{time_str} | {state_str} | {current_state} | LED {'OFF' if current_state else 'ON'}")
                
                time.sleep(1)  # Poll every second
                
            except KeyboardInterrupt:
                print("\n\nExiting reed sensor test...")
                break
                
    except Exception as e:
        print(f"\nError in reed sensor test: {str(e)}")
    
    finally:
        print("\nTest completed.")

if __name__ == "__main__":
    test_reed_sensor()