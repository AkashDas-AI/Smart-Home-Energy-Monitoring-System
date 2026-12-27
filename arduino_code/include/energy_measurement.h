/**
 * @file energy_measurement.h
 * @brief Common electrical measurement data structure and error codes.
 *
 * Mirrors the project's Common Sensor Data Specification so firmware output
 * remains compatible with the Python backend and MQTT schema.
 *
 * Author: Akash Das
 */

#ifndef ENERGY_MEASUREMENT_H
#define ENERGY_MEASUREMENT_H

#include <cstddef>
#include <cstring>

enum class SensorError : unsigned char {
    NONE = 0,
    NOT_INITIALIZED,
    HARDWARE_UNAVAILABLE,
    INVALID_CONFIG,
    COMMUNICATION_ERROR,
    INVALID_READING
};

struct EnergyMeasurement {
    char device_id[32];
    char timestamp[32];        // ISO 8601 UTC (e.g., "2026-12-27T05:30:00Z")
    float voltage_v;           // RMS voltage (V)
    float current_a;           // RMS current (A)
    float active_power_w;      // Active power (W)
    float energy_kwh;          // Cumulative energy (kWh)
    float power_factor;        // Dimensionless [0.0, 1.0]
    float frequency_hz;        // AC frequency (Hz)
    char appliance_status[16]; // "ON", "OFF", or descriptive state
    char source[24];           // "firmware_mock" or "hardware" (Python uses "simulation")

    EnergyMeasurement()
        : voltage_v(0.0f),
          current_a(0.0f),
          active_power_w(0.0f),
          energy_kwh(0.0f),
          power_factor(0.0f),
          frequency_hz(0.0f) {
        device_id[0] = '\0';
        timestamp[0] = '\0';
        appliance_status[0] = '\0';
        source[0] = '\0';
    }

    static void copy_string(char* dest, std::size_t dest_size, const char* src) {
        if (dest == nullptr || dest_size == 0) {
            return;
        }
        if (src == nullptr) {
            dest[0] = '\0';
            return;
        }
        std::strncpy(dest, src, dest_size - 1);
        dest[dest_size - 1] = '\0';
    }

    bool is_valid() const {
        return device_id[0] != '\0' &&
               source[0] != '\0' &&
               voltage_v > 0.0f &&
               current_a >= 0.0f &&
               active_power_w >= 0.0f &&
               energy_kwh >= 0.0f &&
               power_factor >= 0.0f &&
               power_factor <= 1.0f &&
               frequency_hz > 0.0f;
    }
};

#endif // ENERGY_MEASUREMENT_H
