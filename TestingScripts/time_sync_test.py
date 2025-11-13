from utils.config_handler import ConfigHandler
from utils.logger_config import setup_logger
from utils.wifi_handler import WiFiHandler
import ntptime
import time

def test_time_sync():
    """Test time synchronization functionality via NTP."""
    logger = setup_logger('time_sync_test')
    logger.info("Starting time sync test")

    try:
        # Initialize configuration handler
        config_handler = ConfigHandler()
        logger.info("Configuration handler initialized")

        # Initialize WiFi connection
        wifi = WiFiHandler(debug_mode=True)
        if not wifi.initialize():
            logger.error("Failed to initialize WiFi connection")
            return False

        logger.info("WiFi connection established")

        # Wait briefly to ensure stable connection
        time.sleep(1)

        # Test parameters
        num_syncs = 3
        tz_offset_hours = config_handler.get('tz_offset_hours', -5)
        results = []

        for i in range(1, num_syncs + 1):
            logger.info(f"Starting time sync #{i}...")

            start_time = time.ticks_ms()
            try:
                ntptime.host = "pool.ntp.org"
                ntptime.settime()  # sets RTC to UTC

                # Calculate local time
                local_time = time.localtime(time.time() + tz_offset_hours * 3600)
                formatted_time = "{:04d}-{:02d}-{:02d} {:02d}:{:02d}:{:02d}".format(
                    local_time[0], local_time[1], local_time[2],
                    local_time[3], local_time[4], local_time[5]
                )

                success = True
            except Exception as e:
                logger.error(f"Time sync failed: {str(e)}")
                formatted_time = "N/A"
                success = False

            end_time = time.ticks_ms()
            duration = time.ticks_diff(end_time, start_time) / 1000.0
            results.append((i, success, formatted_time, duration))

            if success:
                logger.info(f"Time sync #{i} successful (Duration: {duration:.6f}s)")
                logger.info(f"Local Time: {formatted_time} (TZ offset {tz_offset_hours}h)")
            else:
                logger.error(f"Time sync #{i} failed (Duration: {duration:.6f}s)")

            # Delay between syncs
            time.sleep(5)

        # Print summary table
        print("\n" + "=" * 50)
        print("TIME SYNC TEST SUMMARY")
        print("=" * 50)
        for (i, success, t, d) in results:
            status = "SUCCESS" if success else "FAIL"
            print(f"Sync #{i}: {status:<8} | {t:<20} | {d:.3f}s")
        print("=" * 50 + "\n")

        return all(success for (_, success, _, _) in results)

    except Exception as e:
        logger.error(f"Error during time sync test: {str(e)}")
        return False


# Main execution
test_time_sync()