# MicroPython built-in modules
import time
import machine
import esp32
import gc
import uasyncio as asyncio

# Project modules
from utils.email_handler import EmailHandler
from utils.logger_config import setup_logger, get_timestamp
from utils.config_handler import ConfigHandler
from utils.wifi_handler import WiFiHandler

# Initialize logger
logger = setup_logger('boot')

async def send_boot_email():
    """Async function to send boot status email."""
    try:
        # Initialize configuration handler
        config_handler = ConfigHandler()
        
        # Get configuration values
        debug_mode = config_handler.get('debug_mode', False)
        accelerometer_enabled = config_handler.get('accelerometer_enabled', False)
        reed_switch_enabled = config_handler.get('reed_switch_enabled', False)
        
        # Initialize WiFi handler first
        wifi_handler = WiFiHandler(debug_mode=debug_mode)
        
        # Initialize WiFi connection
        if wifi_handler.initialize():
            # Initialize email handler with existing WiFi connection
            email_handler = EmailHandler(wifi_handler=wifi_handler, debug_mode=debug_mode)
            logger.info("Successfully initialized WiFi and email handler")
            
            # Send boot status email
            success = await email_handler.send_email(
                subject="HomeSensor Device Booted",
                body=
                    "Your HomeSensor device has successfully booted and initialized.\n\n" + 
                    "Status:\n" + 
                    "- WiFi: Connected\n" +
                    "- Email: Functional\n" +
                    "- Time: " + get_timestamp() + "\n\n" +  
                    "Sensor Configuration:\n" +
                    "- Accelerometer: " + ("Enabled" if accelerometer_enabled else "Disabled") + "\n" +
                    "- Reed Switch: " + ("Enabled" if reed_switch_enabled else "Disabled") + "\n\n" +
                    "Note: Disabled sensors will not trigger alerts."
            )
            
            if success:
                logger.info("Boot status email sent successfully")
            else:
                logger.error("Failed to send boot status email")
        else:
            logger.error("Failed to initialize WiFi and email handler")

    except Exception as e:
        logger.critical("Critical error during boot: " + str(e))

try:
    # Run the async boot email function
    asyncio.run(send_boot_email())
except Exception as e:
    logger.critical("Critical error running async boot: " + str(e))
finally:
    # Don't cleanup email_handler here as it needs to be used by code.py
    pass
