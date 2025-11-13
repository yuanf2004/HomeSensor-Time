from machine import Pin, I2C
import time
import math
from LIS3DH.lis3dh import LIS3DH, DATARATE_10, DATARANGE_2

# ==========================
# CONFIGURATION
# ==========================
CALIBRATION_TIME = 3      # seconds to learn baseline
EMA_ALPHA = 0.03          # smoothing factor (lower = slower adaptation)
MOTION_THRESHOLD_G = 0.10   # g-units change to count as motion
PRINT_INTERVAL = 0.1      # seconds (10 Hz nominal sampling)
DEBOUNCE_TIME = 500       # ms between allowed motion detections

# ==========================
# I2C POWER MANAGEMENT
# ==========================
def init_i2c_power():
    print("Initializing I2C power management...")
    i2c_power = Pin(7, Pin.IN)
    time.sleep(0.01)
    rest_level = i2c_power.value()
    i2c_power = Pin(7, Pin.OUT)
    i2c_power.value(not rest_level)
    print(f"I2C power pin set to: {not rest_level}")
    time.sleep(0.1)

# ==========================
# I2C SCANNER
# ==========================
def scan_i2c(i2c):
    print("\n=== I2C Scanner ===")
    devices = i2c.scan()
    if devices:
        print("I2C devices found:", " ".join(f"0x{d:02X}" for d in devices))
    else:
        print("No I2C devices found!")
    return devices

# ==========================
# MAIN TEST FUNCTION
# ==========================
def test_motion():
    print("\n=== LIS3DH EMA + High-Pass Motion Test ===")
    print("Keep the door still during calibration.")
    print("Press Ctrl+C to exit.\n")

    try:
        init_i2c_power()

        i2c = I2C(0, scl=Pin(9), sda=Pin(8), freq=100000)
        devices = scan_i2c(i2c)
        if not devices:
            raise RuntimeError("No I2C devices found! Check wiring.")

        address = 0x19 if 0x19 in devices else 0x18
        print(f"Initializing LIS3DH at address 0x{address:02X}...")
        sensor = LIS3DH(i2c, address=address)
        sensor.data_rate = DATARATE_10
        sensor.data_range = DATARANGE_2
        print("Accelerometer ready at 10 Hz ±2 g")

        # --- Calibration Phase ---
        print(f"\nCalibrating for {CALIBRATION_TIME} s...")
        ema_mag = None
        start = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), start) < CALIBRATION_TIME * 1000:
            x, y, z = sensor.acceleration
            mag = math.sqrt(x*x + y*y + z*z) / 9.80665  # convert m/s² → g
            ema_mag = mag if ema_mag is None else (1 - EMA_ALPHA) * ema_mag + EMA_ALPHA * mag
            time.sleep(PRINT_INTERVAL)
        print(f"Calibration complete. Baseline magnitude ≈ {ema_mag:.3f} g\n")

        last_trigger = 0
        print("Time     | Mag(g) | ΔMag | Motion?")
        print("-" * 36)

        # --- Continuous Loop ---
        while True:
            x, y, z = sensor.acceleration
            mag = math.sqrt(x*x + y*y + z*z) / 9.80665  # in g

            # Update EMA baseline
            ema_mag = (1 - EMA_ALPHA) * ema_mag + EMA_ALPHA * mag

            # High-pass difference
            delta = mag - ema_mag
            motion_detected = abs(delta) > MOTION_THRESHOLD_G

            # Print output
            t = time.localtime()
            t_str = "{:02d}:{:02d}:{:02d}".format(t[3], t[4], t[5])
            print(f"{t_str} | {mag:6.3f} | {delta:+6.3f} | {motion_detected}")

            # Optional debounce printing / alert
            now = time.ticks_ms()
            if motion_detected and time.ticks_diff(now, last_trigger) > DEBOUNCE_TIME:
                print(">>> Motion detected! <<<\n")
                last_trigger = now

            time.sleep(PRINT_INTERVAL)

    except KeyboardInterrupt:
        print("\nExiting motion test...")

    except Exception as e:
        print(f"\nError: {e}")

    finally:
        print("\nTest completed.")

# ==========================
# MAIN ENTRY
# ==========================
if __name__ == "__main__":
    test_motion()
