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

#include <cmath>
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
        if (device_id[0] == '\0' || source[0] == '\0' || appliance_status[0] == '\0') {
            return false;
        }

        const bool valid_source =
            std::strcmp(source, "simulation") == 0 ||
            std::strcmp(source, "firmware_mock") == 0 ||
            std::strcmp(source, "hardware") == 0;
        if (!valid_source) {
            return false;
        }

        const bool is_on = std::strcmp(appliance_status, "ON") == 0;
        const bool is_off = std::strcmp(appliance_status, "OFF") == 0;
        if (!is_on && !is_off) {
            return false;
        }

        if (!std::isfinite(voltage_v) ||
            !std::isfinite(current_a) ||
            !std::isfinite(active_power_w) ||
            !std::isfinite(energy_kwh) ||
            !std::isfinite(power_factor) ||
            !std::isfinite(frequency_hz)) {
            return false;
        }

        if (voltage_v <= 0.0f ||
            current_a < 0.0f ||
            active_power_w < 0.0f ||
            energy_kwh < 0.0f ||
            power_factor < 0.0f ||
            power_factor > 1.0f ||
            frequency_hz <= 0.0f) {
            return false;
        }

        if (is_off) {
            return current_a == 0.0f && active_power_w == 0.0f;
        }

        const float expected_power_w = voltage_v * current_a * power_factor;
        const float rel_tol = 0.01f * expected_power_w;
        const float tolerance_w = rel_tol > 0.1f ? rel_tol : 0.1f;
        return std::fabs(active_power_w - expected_power_w) <= tolerance_w;
    }
};

#endif // ENERGY_MEASUREMENT_H
