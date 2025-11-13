from utils.email_handler import EmailHandler
from utils.config_handler import ConfigHandler
from utils.logger_config import setup_logger
import time

def test_email():
    """Test email functionality with ESP32 configuration."""
    logger = setup_logger('email_test')
    logger.info("Starting email test")
    
    try:
        # Initialize config handler first
        config_handler = ConfigHandler()
        logger.info("Configuration handler initialized")
        
        # Initialize email handler with debug mode
        email_handler = EmailHandler(debug_mode=True)
        logger.info("Email handler initialized")
        
        # Initialize WiFi connection
        if not email_handler.initialize():
            logger.error("Failed to initialize WiFi connection")
            return False
        
        logger.info("WiFi connection established")
        
        # Wait for connection to stabilize
        time.sleep(1)
        
        # Send first test email with empty body
        logger.info("Sending first email (empty body)...")
        subject1 = "ALERT - HomeSensor"
        body1 = ""
        
        start_time1 = time.ticks_ms()
        success1 = email_handler.send_email(subject1, body1)
        end_time1 = time.ticks_ms()
        duration1 = time.ticks_diff(end_time1, start_time1) / 1000.0  # Convert to seconds
        
        if success1:
            logger.info(f"First email sent successfully (Duration: {duration1:.6f}s)")
        else:
            logger.error("First email failed")
        
        # Wait a bit between emails
        time.sleep(5)
        
        # Send second test email with body
        logger.info("Sending second email (with body)...")
        subject2 = "ALERT - HomeSensor"
        
        # Get current network info
        network_info = email_handler.wifi.get_current_network()
        network_name = network_info.get('ssid', 'Unknown Network') if network_info else 'Unknown Network'
        
        # Format time for MicroPython
        current_time = time.localtime()
        time_str = "{:04d}-{:02d}-{:02d} {:02d}:{:02d}:{:02d}".format(
            current_time[0], current_time[1], current_time[2],
            current_time[3], current_time[4], current_time[5]
        )
        
        body2 = """⚠️ Reed Sensor Alert ⚠️

A door or window sensor has been triggered!

Time of Alert: {}
Device Network: {}

This alert indicates that a monitored door or window has been opened. Please check your property immediately if this was not expected.

---
HomeSensor Security System
Automated Alert - Do Not Reply""".format(time_str, network_name)

        start_time2 = time.ticks_ms()
        success2 = email_handler.send_email(subject2, body2)
        end_time2 = time.ticks_ms()
        duration2 = time.ticks_diff(end_time2, start_time2) / 1000.0  # Convert to seconds
        
        if success2:
            logger.info(f"Second email sent successfully (Duration: {duration2:.6f}s)")
        else:
            logger.error("Second email failed")
        
        # Print summary
        print("\n" + "="*50)
        print("EMAIL TEST SUMMARY")
        print("="*50)
        print(f"Email 1 (empty body) - Duration: {duration1:.6f} seconds")
        print(f"Email 2 (with body)  - Duration: {duration2:.6f} seconds")
        print(f"Difference: {abs(duration2 - duration1):.6f} seconds")
        print("="*50 + "\n")
        
        return success1 and success2
        
    except Exception as e:
        logger.error(f"Error during email test: {str(e)}")
        return False

# Main execution
test_email()