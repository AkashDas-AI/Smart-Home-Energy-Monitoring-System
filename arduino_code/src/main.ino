/**
 * @file main.ino
 * @brief Hardware-independent ESP32 firmware entry point skeleton.
 *
 * Defaults to MockPzemSensor (source = "firmware_mock") because physical
 * ESP32 and PZEM-004T V3 hardware are not currently available.
 * Set USE_MOCK_PZEM to 0 only after implementing real UART2 hardware code
 * inside Pzem004tV3Adapter and verifying PCB TTL voltage levels.
 *
 * NOTE: Not yet compiled with Arduino IDE / PlatformIO (toolchain not installed).
 * MQTT publishing is intentionally deferred to Phase 3.
 *
 * Author: Akash Das
 */

#include <Arduino.h>

#include "energy_measurement.h"
#include "energy_sensor_interface.h"
#include "esp32_config.h"
#include "mock_pzem_sensor.h"
#include "pzem_hardware_adapter.h"

#define USE_MOCK_PZEM 1

#if USE_MOCK_PZEM
static MockPzemSensor sensor_adapter;
#else
static Pzem004tV3Adapter sensor_adapter(Esp32Config::HARDWARE_DEVICE_ID);
#endif

static IEnergySensor* active_sensor = &sensor_adapter;
static unsigned long last_sample_ms = 0UL;

void setup() {
    Serial.begin(115200);
    if (!active_sensor->begin()) {
        Serial.print("Sensor initialization failed. Error code: ");
        Serial.println(static_cast<int>(active_sensor->last_error()));
    } else {
        Serial.print("Sensor initialized. Source: ");
        Serial.println(active_sensor->source_name());
    }
    last_sample_ms = millis();
}

void loop() {
    const unsigned long now_ms = millis();
    const unsigned long elapsed_ms = now_ms - last_sample_ms;

    if (elapsed_ms >= Esp32Config::SAMPLE_INTERVAL_MS) {
        last_sample_ms = now_ms;
        EnergyMeasurement reading;

        if (active_sensor->read(reading, elapsed_ms, "")) {
            Serial.print("source=");
            Serial.print(reading.source);
            Serial.print(" V=");
            Serial.print(reading.voltage_v, 2);
            Serial.print(" I=");
            Serial.print(reading.current_a, 4);
            Serial.print(" P=");
            Serial.print(reading.active_power_w, 2);
            Serial.print(" E=");
            Serial.print(reading.energy_kwh, 6);
            Serial.print(" PF=");
            Serial.print(reading.power_factor, 3);
            Serial.print(" F=");
            Serial.println(reading.frequency_hz, 2);
        } else {
            Serial.print("Sensor read error: ");
            Serial.println(static_cast<int>(active_sensor->last_error()));
        }
    }
}
