# MicroPython built-in modules
import time
import machine
import esp32
import gc
import uasyncio as asyncio
import ntptime

# Project modules
from utils.email_handler import EmailHandler
from utils.logger_config import setup_logger
from utils.speakers import SpeakerHandler
from utils.wifi_handler import WiFiHandler
from utils.config_handler import ConfigHandler
from REED.reed_switch_handler import ReedSwitchHandler
from LIS3DH.accelerometer_handler import AccelerometerHandler

# Enable automatic garbage collection
gc.enable()
gc.collect()  # Initial collection

# Ensure consistent CPU frequency
if machine.freq() > 80000000:
    machine.freq(80000000)  # Set to 80MHz if not already set

class TaskScheduler:
    """Main task scheduler for the HomeSensor system.
    
    This class manages all periodic tasks including:
    - Sensor monitoring (reed switch, accelerometer)
    - Configuration management
    - Status reporting
    - Alert handling
    
    The scheduler ensures proper timing and error handling for all tasks,
    and maintains the overall system state.
    """
    
    def __init__(self):
        """Initialize the task scheduler.
        
        Sets up all required handlers and configurations. The initialization
        sequence is:
        1. Basic state setup
        2. Configuration loading
        3. WiFi initialization
        4. Component initialization
        5. Sensor setup
        
        Raises:
            ConfigError: If configuration loading fails
            InitializationError: If critical component initialization fails
        """
        # Initialize basic state first
        self.running = True
        self._alarm_active = False  # Track alarm state
        
        # Initialize logger
        self.logger = setup_logger('TaskScheduler')
        
        # Initialize configuration handler
        try:
            self.config_handler = ConfigHandler()
        except Exception as e:
            self.logger.error(f"Error loading configuration: {str(e)}")
            raise

        # Get configuration values
        self.debug_mode = self.config_handler.get('debug_mode', False)
        if self.debug_mode:
            self.logger.debug("Debug mode enabled")
            self.logger.debug("Initializing handlers with debug mode...")
        
        # Get sensor enable flags
        self.accelerometer_enabled = self.config_handler.get('accelerometer_enabled', False)
        self.reed_switch_enabled = self.config_handler.get('reed_switch_enabled', False)
        
        # Get existing WiFi handler instance
        self.wifi_handler = WiFiHandler(debug_mode=self.debug_mode)  # Will return existing instance
        
        # Initialize handlers with existing WiFi connection
        self.email_handler = EmailHandler(wifi_handler=self.wifi_handler, debug_mode=self.debug_mode)
        self.speaker_handler = SpeakerHandler(debug_mode=self.debug_mode)
        
        # Only initialize enabled sensors
        if self.reed_switch_enabled:
            self.reed_switch = ReedSwitchHandler(config=self.config_handler.get_config(), debug_mode=self.debug_mode)
            self.logger.info("Reed switch monitoring enabled")
        else:
            self.reed_switch = None
            self.logger.info("Reed switch monitoring disabled")
            
        if self.accelerometer_enabled:
            # Initialize accelerometer but defer calibration until after boot email completes
            self.accelerometer = AccelerometerHandler(config=self.config_handler.get_config(), debug_mode=self.debug_mode, defer_calibration=True)
            self.logger.info("Accelerometer monitoring enabled (calibration deferred)")
        else:
            self.accelerometer = None
            self.logger.info("Accelerometer monitoring disabled")
        
        # Define intervals (in seconds)
        self.CONFIG_CHECK_INTERVAL = self.config_handler.get('config_check_minutes', 1440) * 60
        self.REED_CHECK_INTERVAL = 0.5  # 2 Hz (0.5 second sleep)
        self.ACCELEROMETER_CHECK_INTERVAL = 0.1  # 10 Hz (0.1 second sleep)
        self.STATUS_EMAIL_INTERVAL = self.config_handler.get('status_email_minutes', 1440) * 60
        self.TIME_SYNC_INTERVAL = self.config_handler.get('time_sync_minutes', 1440) * 60  # default: 24h
        self.TZ_OFFSET_HOURS = self.config_handler.get('tz_offset_hours', 0)  # e.g., -5 for EST, -4 for EDT
        
        # Task references for cleanup
        self.tasks = []
            
    async def _reed_switch_task(self):
        """Async task for reed switch monitoring.
        
        Continuously checks the reed switch state at 2Hz frequency.
        If triggered, sends an alert email and activates the alarm.
        
        Note:
            - Only runs if reed switch is enabled and initialized
            - Uses _handle_reed_alert for alert processing
            - Runs indefinitely until task is cancelled
        """
        if not self.reed_switch_enabled or not self.reed_switch:
            self.logger.info("Reed switch task not starting - sensor disabled")
            return
            
        self.logger.info("Reed switch monitoring task started")
        while self.running:
            try:
                self.logger.debug("Checking reed switch state...")
                triggered, _ = self.reed_switch.check_state()
                if triggered:
                    await self._handle_reed_alert()
            except Exception as e:
                self.logger.error(f"Reed switch check failed: {str(e)}")
            
            await asyncio.sleep(self.REED_CHECK_INTERVAL)

    async def _accelerometer_task(self):
        """Async task for accelerometer monitoring.
        
        Continuously reads accelerometer data and detects motion using EMA algorithm.
        If motion is detected (magnitude change exceeds threshold), sends an alert email 
        and activates the alarm.
        
        Note:
            - Only runs if accelerometer is enabled and initialized
            - Uses exponential moving average (EMA) for baseline tracking
            - Detects motion by comparing current magnitude to EMA baseline
            - Uses _handle_accelerometer_alert for alert processing
            - Runs indefinitely until task is cancelled
        """
        if not self.accelerometer_enabled or not self.accelerometer:
            self.logger.info("Accelerometer task not starting - sensor disabled")
            return
            
        self.logger.info("Accelerometer monitoring task started")
        while self.running:
            try:
                self.logger.debug("Reading accelerometer data...")
                accel_data = self.accelerometer.read_acceleration()
                if accel_data and accel_data['motion_detected']:
                    await self._handle_accelerometer_alert()
            except Exception as e:
                self.logger.error(f"Accelerometer check failed: {str(e)}")
            
            await asyncio.sleep(self.ACCELEROMETER_CHECK_INTERVAL)

    def _get_formatted_time(self, timestamp=None):
        """Format timestamp for logging.
        
        Args:
            timestamp (float, optional): Unix timestamp to format.
                Defaults to current time if None.
                
        Returns:
            str: Formatted time string
        """
        try:
            t = time.localtime(timestamp) if timestamp else time.localtime()
            return time.strftime("%Y-%m-%d %H:%M:%S", t)
        except Exception as e:
            self.logger.error(f"Time formatting failed: {str(e)}")
            return "Unknown Time"

    async def _configuration_task(self):
        """Async task for configuration monitoring.
        
        Periodically reloads configuration from file and applies any changes.
        This includes sensor enable/disable, interval updates, and other settings.
        
        Note:
            - Runs at interval defined by CONFIG_CHECK_INTERVAL
            - Uses _apply_config_changes to handle configuration updates
            - Maintains previous config on reload failure
            - Runs indefinitely until task is cancelled
        """
        self.logger.info("Configuration monitoring task started")
        while self.running:
            await asyncio.sleep(self.CONFIG_CHECK_INTERVAL)
            
            try:
                self.logger.debug("Checking for configuration updates...")
                if self.config_handler.reload_config():
                    self._apply_config_changes()
            except Exception as e:
                self.logger.error(
                    f"Configuration check failed: {str(e)}. "
                    f"Current config state - Reed: {self.reed_switch_enabled}, "
                    f"Accel: {self.accelerometer_enabled}"
                )

    async def _status_email_task(self):
        """Async task for periodic status emails.
        
        Sends a status email containing current device state, including:
        - WiFi connection status and IP
        - Sensor states (enabled/disabled)
        - System uptime and health
        
        Note:
            - Runs at interval defined by STATUS_EMAIL_INTERVAL
            - Uses _send_device_status for email content generation
            - Requires active WiFi connection
            - Runs indefinitely until task is cancelled
        """
        self.logger.info("Status email task started")
        while self.running:
            await asyncio.sleep(self.STATUS_EMAIL_INTERVAL)
            
            try:
                self.logger.debug("Sending status email...")
                await self._send_device_status()
            except Exception as e:
                self.logger.error(
                    f"Status email failed: {str(e)}. "
                    f"WiFi connected: {self.wifi_handler.is_connected()}"
                )

    async def _wifi_monitor_task(self):
        """Async task for WiFi connection monitoring.
        
        Periodically checks WiFi connection and attempts reconnection if needed.
        
        Note:
            - Runs every 30 seconds
            - Attempts reconnection if WiFi is down
            - Runs indefinitely until task is cancelled
        """
        self.logger.info("WiFi monitoring task started")
        while self.running:
            try:
                if not self.wifi_handler.is_connected():
                    self.logger.warning("WiFi connection lost, attempting to reconnect...")
                    if not self.wifi_handler.reconnect():
                        self.logger.error("Failed to reconnect to WiFi")
                    else:
                        self.logger.info("Successfully reconnected to WiFi")
            except Exception as e:
                self.logger.error(f"WiFi monitoring error: {str(e)}")
            
            await asyncio.sleep(30)  # Check WiFi every 30 seconds

    async def _time_sync_task(self):
        """Periodically sync system time from NTP and log current local time.
        
        Uses ntptime to set RTC to UTC, then applies a configurable timezone offset
        (TZ_OFFSET_HOURS) when logging. Retries with exponential backoff on failure.
        """
        self.logger.info("Time sync task started")
        backoff = 10  # seconds, exponential up to 10 minutes
        
        while self.running:
            try:
                # Ensure WiFi is up before attempting NTP
                if not self.wifi_handler.is_connected():
                    self.logger.debug("Time sync skipped: WiFi not connected")
                    await asyncio.sleep(5)
                    continue
                
                # Perform NTP sync (sets RTC to UTC)
                ntptime.host = "pool.ntp.org"
                self.logger.debug("Syncing time via NTP...")
                ntptime.settime()
                
                # Compute and log local time using configured offset
                now_local = time.localtime(time.time() + self.TZ_OFFSET_HOURS * 3600)
                pretty = time.strftime("%Y-%m-%d %H:%M:%S", now_local)
                self.last_time_sync = pretty  # optional: expose last sync timestamp
                self.logger.info(f"Time synced successfully: {pretty} (TZ offset {self.TZ_OFFSET_HOURS}h)")
                
                # Reset backoff on success and wait until next scheduled sync
                backoff = 10
                await asyncio.sleep(self.TIME_SYNC_INTERVAL)
            
            except Exception as e:
                self.logger.error(f"Time sync failed: {str(e)}")
                # Exponential backoff, capped at 10 minutes
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 600)

    async def _startup_calibration_task(self):
        """Async task to perform accelerometer calibration after boot.
        
        Waits for a short delay after boot to ensure the boot email has been sent,
        then performs the accelerometer calibration.
        
        Note:
            - Runs once during startup
            - Only runs if accelerometer is enabled
            - Waits 2 seconds to ensure boot email process completes
        """
        if not self.accelerometer_enabled or not self.accelerometer:
            return
        
        try:
            # Wait for boot email to complete
            self.logger.info("Waiting for boot process to complete before accelerometer calibration...")
            await asyncio.sleep(2)
            
            # Perform calibration if not already calibrated
            if not self.accelerometer.calibrated:
                self.logger.info("Starting accelerometer calibration now...")
                self.accelerometer._calibrate_ema()
                self.logger.info("Accelerometer calibration complete - monitoring can begin")
        except Exception as e:
            self.logger.error(f"Failed to calibrate accelerometer during startup: {str(e)}")

    async def cleanup(self):
        """Clean up all resources before shutdown"""
        self.logger.info("Starting cleanup process...")
        
        # Cancel all running tasks
        self.logger.debug("Cancelling all async tasks...")
        for task in self.tasks:
            try:
                task.cancel()
            except Exception as e:
                self.logger.error(f"Error cancelling task: {str(e)}")
        
        # Wait for tasks to finish cancelling
        if self.tasks:
            try:
                await asyncio.gather(*self.tasks, return_exceptions=True)
            except Exception as e:
                self.logger.debug(f"Task cancellation completed with exceptions: {str(e)}")
        
        # Try to send a final status email if WiFi is connected
        if self.wifi_handler.is_connected():
            try:
                await self.email_handler.send_email(
                    subject="HomeSensor Device Shutdown",
                    body="The HomeSensor device is performing a clean shutdown."
                )
            except Exception as e:
                self.logger.error(f"Failed to send shutdown email: {str(e)}")
        
        try:
            # Clean up reed switch handler if it was enabled
            if self.reed_switch_enabled and self.reed_switch:
                self.logger.debug("Cleaning up reed switch handler...")
                try:
                    self.reed_switch.cleanup()
                    self.logger.debug("Reed switch handler cleanup completed")
                except Exception as e:
                    self.logger.error(f"Error cleaning up reed switch handler: {str(e)}")
            
            # Clean up accelerometer handler if it was enabled
            if self.accelerometer_enabled and self.accelerometer:
                self.logger.debug("Cleaning up accelerometer handler...")
                try:
                    self.accelerometer.cleanup()
                    self.logger.debug("Accelerometer handler cleanup completed")
                except Exception as e:
                    self.logger.error(f"Error cleaning up accelerometer handler: {str(e)}")
            
            # Clean up speaker
            try:
                self.logger.debug("Cleaning up speaker handler...")
                self.speaker_handler.cleanup()
                self.logger.debug("Speaker handler cleanup completed")
            except Exception as e:
                self.logger.error(f"Error cleaning up speaker handler: {str(e)}")
            
            self.logger.info("Cleanup process completed")
            
        except Exception as e:
            self.logger.error(f"Error during cleanup: {str(e)}")
            
    async def _handle_reed_alert(self):
        """Handle reed switch alert."""
        self.logger.debug("Reed switch triggered, sending alert...")
        if await self.email_handler.send_reed_alert_email():
            self.logger.info("Reed switch alert email sent successfully")
        else:
            self.logger.error("Failed to send reed switch alert email")
        self._set_alarm(True, duration=1)
    
    async def _handle_accelerometer_alert(self):
        """Handle accelerometer alert."""
        self.logger.debug("Acceleration thresholds exceeded, sending alert...")
        if await self.email_handler.send_accelerometer_alert_email():
            self.logger.info("Accelerometer alert email sent successfully")
        else:
            self.logger.error("Failed to send accelerometer alert email")
        self._set_alarm(True, duration=1)
    
    def _set_alarm(self, state, duration=None):
        """Set alarm state with optional duration.
        
        Args:
            state (bool): True to turn alarm on, False to turn it off
            duration (float, optional): Duration in seconds (currently not implemented
                for auto-off due to MicroPython threading limitations)
                
        Note:
            Duration-based auto-off would require threading or timer mechanisms
            which are complex in MicroPython. For now, the alarm stays on until
            manually turned off or the device resets.
        """
        try:
            self.speaker_handler.set_alarm_state(state)
            self._alarm_active = state
            if self.debug_mode:
                self.logger.debug(f"Alarm state set to: {'ON' if state else 'OFF'}")
        except Exception as e:
            self.logger.error(f"Failed to set alarm state: {str(e)}")
    
    async def _send_device_status(self):
        """Send device status email."""
        network_info = self.wifi_handler.get_current_network()
        ip_address = self.wifi_handler.get_ip_address()
        wifi_status = (
            f"Connected to {network_info['ssid']}" if network_info else "Disconnected"
        )
        
        status_body = (
            "Home Sensor Status Report\n\n"
            f"Device Status:\n"
            f"- WiFi: {wifi_status}\n"
            f"- IP Address: {ip_address or 'Not Available'}\n"
            f"- Reed Switch: {'Enabled' if self.reed_switch_enabled else 'Disabled'}\n"
            f"- Accelerometer: {'Enabled' if self.accelerometer_enabled else 'Disabled'}\n"
        )
        
        if await self.email_handler.send_email(
            subject="Home Sensor Status Report",
            body=status_body
        ):
            self.logger.info("Status email sent successfully")
        else:
            self.logger.error("Failed to send status email")
    
    def _apply_config_changes(self):
        """Apply configuration changes after reload."""
        self.logger.info("Applying configuration changes...")
        
        # Check for sensor state changes
        new_reed_enabled = self.config_handler.get('reed_switch_enabled', False)
        new_accel_enabled = self.config_handler.get('accelerometer_enabled', False)
        
        # Handle reed switch changes
        if new_reed_enabled != self.reed_switch_enabled:
            if new_reed_enabled:
                try:
                    self.reed_switch = ReedSwitchHandler(config=self.config_handler.get_config(), debug_mode=self.debug_mode)
                    self.last_reed_check = time.time()
                    self.logger.info("Reed switch monitoring enabled")
                except Exception as e:
                    self.logger.error(f"Failed to initialize reed switch: {str(e)}")
                    new_reed_enabled = False
            else:
                if self.reed_switch:
                    try:
                        self.reed_switch.cleanup()
                    except Exception as e:
                        self.logger.error(f"Error cleaning up reed switch: {str(e)}")
                    self.reed_switch = None
                    self.logger.info("Reed switch monitoring disabled")
            self.reed_switch_enabled = new_reed_enabled
        
        # Handle accelerometer changes
        if new_accel_enabled != self.accelerometer_enabled:
            if new_accel_enabled:
                try:
                    self.accelerometer = AccelerometerHandler(config=self.config_handler.get_config(), debug_mode=self.debug_mode)
                    self.logger.info("Accelerometer monitoring enabled")
                except Exception as e:
                    self.logger.error(f"Failed to initialize accelerometer: {str(e)}")
                    new_accel_enabled = False
            else:
                if self.accelerometer:
                    try:
                        self.accelerometer.cleanup()
                    except Exception as e:
                        self.logger.error(f"Error cleaning up accelerometer: {str(e)}")
                    self.accelerometer = None
                    self.logger.info("Accelerometer monitoring disabled")
            self.accelerometer_enabled = new_accel_enabled
        
        # Update intervals
        self.CONFIG_CHECK_INTERVAL = self.config_handler.get('config_check_minutes', 1440) * 60
        self.STATUS_EMAIL_INTERVAL = self.config_handler.get('status_email_minutes', 1440) * 60
    
    def stop(self):
        """Stop the task scheduler"""
        self.running = False
    
    async def run_all_tasks(self):
        """Start and run all async tasks concurrently.
        
        Creates tasks for:
        - Startup calibration (one-time, if accelerometer enabled)
        - Reed switch monitoring (if enabled)
        - Accelerometer monitoring (if enabled)
        - Configuration monitoring
        - Status email sending
        - WiFi connection monitoring
        
        All tasks run concurrently using asyncio.gather().
        """
        self.logger.info("Starting all async tasks...")
        
        # Create all tasks
        task_list = [
            asyncio.create_task(self._startup_calibration_task()),
            asyncio.create_task(self._reed_switch_task()),
            #asyncio.create_task(self._accelerometer_task()),
            asyncio.create_task(self._configuration_task()),
            asyncio.create_task(self._status_email_task()),
            asyncio.create_task(self._wifi_monitor_task()),
            asyncio.create_task(self._time_sync_task())
        ]
        
        # Store task references for cleanup
        self.tasks = task_list
        
        self.logger.info("All tasks created and running concurrently")
        
        # Run all tasks concurrently
        try:
            await asyncio.gather(*task_list)
        except asyncio.CancelledError:
            self.logger.info("Tasks cancelled")
        except Exception as e:
            self.logger.error(f"Error in task execution: {str(e)}")
            raise

async def main():
    """Main async function to run the HomeSensor system."""
    scheduler = None
    logger = setup_logger('main')
    
    try:
        scheduler = TaskScheduler()
        logger.info("Starting RTOS-based monitoring system - all sensors running concurrently...")
        
        # Run all tasks concurrently
        await scheduler.run_all_tasks()
                
    except Exception as e:
        logger.critical(f"Critical error in main program: {str(e)}")
        if scheduler:
            # Try to send a final status email before exiting if WiFi is connected
            try:
                if scheduler.wifi_handler.is_connected():
                    await scheduler.email_handler.send_email(
                        subject="Home Sensor Critical Error",
                        body=f"The system encountered a critical error: {str(e)}\n"
                             f"WiFi Status: {'Connected' if scheduler.wifi_handler.is_connected() else 'Disconnected'}\n"
                             f"Network Info: {scheduler.wifi_handler.get_current_network()}\n"
                             f"The service will attempt to restart in 60 seconds."
                    )
                else:
                    logger.error("Cannot send error email - WiFi is disconnected")
            except Exception as email_error:
                logger.error(f"Failed to send error notification email: {str(email_error)}")
    finally:
        if scheduler:
            logger.info("Performing cleanup before shutdown...")
            try:
                await scheduler.cleanup()
                logger.info("Cleanup completed successfully")
            except Exception as cleanup_error:
                logger.error(f"Error during cleanup: {str(cleanup_error)}")
        logger.warning("Restarting in 60 seconds...")
        await asyncio.sleep(60)
        machine.reset()  # Reset the device instead of restarting the script

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger = setup_logger('main')
        logger.info("Program interrupted by user")
    except Exception as e:
        logger = setup_logger('main')
        logger.critical(f"Fatal error: {str(e)}")
        time.sleep(60)
        machine.reset()
