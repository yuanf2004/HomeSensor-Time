#!/bin/bash

# ESP32 upload script
ESP_PORT="/dev/cu.usbmodem1101"
ESP_PORT_ALT="/dev/cu.usbmodem101"

# Function to handle errors
handle_error() {
    if [ $? -ne 0 ]; then
        echo "Error: $1"
        echo "Continue anyway? (y/n)"
        read -r response
        if [ "$response" != "y" ]; then
            exit 1
        fi
    fi
}

# Check if the ESP32 port exists, try alternative if primary not found
if [ ! -e "$ESP_PORT" ]; then
    echo "Primary port $ESP_PORT not found, trying alternative..."
    if [ -e "$ESP_PORT_ALT" ]; then
        ESP_PORT="$ESP_PORT_ALT"
        echo "Using alternative port: $ESP_PORT"
    else
        echo "Error: Neither ESP32 port found!"
        echo "Available ports:"
        ls /dev/cu.*
        exit 1
    fi
else
    echo "Using primary port: $ESP_PORT"
fi

echo "Creating directories (if they don't exist)..."
# Create main directories with exists-okay flag
ampy --port $ESP_PORT mkdir --exists-okay /LIS3DH
handle_error "Failed to create /LIS3DH directory"

ampy --port $ESP_PORT mkdir --exists-okay /REED
handle_error "Failed to create /REED directory"

ampy --port $ESP_PORT mkdir --exists-okay /utils
handle_error "Failed to create /utils directory"

ampy --port $ESP_PORT mkdir --exists-okay /TestingScripts
handle_error "Failed to create /TestingScripts directory"

echo "Copying root directory files..."
# Copy root directory files
ampy --port $ESP_PORT put ESP32-S2-Clone/boot.py /boot.py
handle_error "Failed to copy boot.py"

ampy --port $ESP_PORT put ESP32-S2-Clone/code.py /code.py
handle_error "Failed to copy code.py"

ampy --port $ESP_PORT put ESP32-S2-Clone/configuration.json /configuration.json
handle_error "Failed to copy configuration.json"

echo "Copying LIS3DH files..."
# Copy LIS3DH directory files
ampy --port $ESP_PORT put ESP32-S2-Clone/LIS3DH/__init__.py /LIS3DH/__init__.py
handle_error "Failed to copy LIS3DH/__init__.py"

ampy --port $ESP_PORT put ESP32-S2-Clone/LIS3DH/accelerometer_handler.py /LIS3DH/accelerometer_handler.py
handle_error "Failed to copy LIS3DH/accelerometer_handler.py"

ampy --port $ESP_PORT put ESP32-S2-Clone/LIS3DH/i2c_helpers.py /LIS3DH/i2c_helpers.py
handle_error "Failed to copy LIS3DH/i2c_helpers.py"

ampy --port $ESP_PORT put ESP32-S2-Clone/LIS3DH/lis3dh.py /LIS3DH/lis3dh.py
handle_error "Failed to copy LIS3DH/lis3dh.py"

echo "Copying REED files..."
# Copy REED directory files
ampy --port $ESP_PORT put ESP32-S2-Clone/REED/__init__.py /REED/__init__.py
handle_error "Failed to copy REED/__init__.py"

ampy --port $ESP_PORT put ESP32-S2-Clone/REED/reed_switch_handler.py /REED/reed_switch_handler.py
handle_error "Failed to copy REED/reed_switch_handler.py"

echo "Copying utils files..."
# Copy utils directory files
ampy --port $ESP_PORT put ESP32-S2-Clone/utils/__init__.py /utils/__init__.py
handle_error "Failed to copy utils/__init__.py"

ampy --port $ESP_PORT put ESP32-S2-Clone/utils/config_handler.py /utils/config_handler.py
handle_error "Failed to copy utils/config_handler.py"

ampy --port $ESP_PORT put ESP32-S2-Clone/utils/email_handler.py /utils/email_handler.py
handle_error "Failed to copy utils/email_handler.py"

ampy --port $ESP_PORT put ESP32-S2-Clone/utils/logger_config.py /utils/logger_config.py
handle_error "Failed to copy utils/logger_config.py"

ampy --port $ESP_PORT put ESP32-S2-Clone/utils/speakers.py /utils/speakers.py
handle_error "Failed to copy utils/speakers.py"

ampy --port $ESP_PORT put ESP32-S2-Clone/utils/wifi_handler.py /utils/wifi_handler.py
handle_error "Failed to copy utils/wifi_handler.py"

echo "Copying testing scripts..."
# Copy testing scripts
ampy --port $ESP_PORT put TestingScripts/wifi_test.py /TestingScripts/wifi_test.py
handle_error "Failed to copy TestingScripts/wifi_test.py"

ampy --port $ESP_PORT put TestingScripts/email_test.py /TestingScripts/email_test.py
handle_error "Failed to copy TestingScripts/email_test.py"

ampy --port $ESP_PORT put TestingScripts/LIS3DH_rolling_test.py /TestingScripts/LIS3DH_rolling_test.py
handle_error "Failed to copy TestingScripts/LIS3DH_rolling_test.py"

ampy --port $ESP_PORT put TestingScripts/reed_sensor_test.py /TestingScripts/reed_sensor_test.py
handle_error "Failed to copy TestingScripts/reed_sensor_test.py"

ampy --port $ESP_PORT put TestingScripts/read_emails_imap.py /TestingScripts/read_emails_imap.py
handle_error "Failed to copy TestingScripts/read_emails_imap.py"

echo "Upload complete! All files have been transferred to the ESP32."