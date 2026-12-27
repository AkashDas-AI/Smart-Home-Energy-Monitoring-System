/**
 * @file mock_pzem_sensor.cpp
 * @brief Implementation of the hardware-independent MockPzemSensor adapter.
 *
 * Uses only standard C++ headers so it can be unit-tested on a host machine
 * or compiled inside an ESP32 Arduino sketch.
 *
 * Author: Akash Das
 */

#include "mock_pzem_sensor.h"

namespace {
float clamp_float(float value, float min_val, float max_val) {
    if (value < min_val) {
        return min_val;
    }
    if (value > max_val) {
        return max_val;
    }
    return value;
}
} // namespace

MockPzemSensor::MockPzemSensor(const MockPzemConfig& config)
    : config_(config),
      initialized_(false),
      has_previous_reading_(false),
      energy_kwh_(0.0f),
      last_power_w_(0.0f),
      rng_state_(config.random_seed == 0U ? 1U : config.random_seed),
      last_error_(SensorError::NOT_INITIALIZED) {}

bool MockPzemSensor::validate_config() const {
    if (config_.device_id == nullptr || config_.device_id[0] == '\0') {
        return false;
    }
    if (config_.nominal_voltage_v <= 0.0f ||
        config_.voltage_variation_v < 0.0f ||
        config_.voltage_variation_v >= config_.nominal_voltage_v) {
        return false;
    }
    if (config_.nominal_power_w <= 0.0f ||
        config_.power_variation_pct < 0.0f ||
        config_.power_variation_pct > 0.5f) {
        return false;
    }
    if (config_.nominal_power_factor <= 0.0f ||
        config_.nominal_power_factor > 1.0f ||
        config_.pf_variation < 0.0f ||
        config_.pf_variation > 0.25f) {
        return false;
    }
    if (config_.nominal_frequency_hz <= 0.0f ||
        config_.frequency_variation_hz < 0.0f ||
        config_.frequency_variation_hz >= config_.nominal_frequency_hz) {
        return false;
    }
    if (config_.max_integration_gap_ms == 0UL) {
        return false;
    }
    return true;
}

float MockPzemSensor::next_unit_float() {
    // Simple deterministic LCG for repeatable mock variation without std::random overhead.
    rng_state_ = rng_state_ * 1664525U + 1013904223U;
    const float normalized = static_cast<float>(rng_state_ & 0x00FFFFFFU) / 16777215.0f;
    return (normalized * 2.0f) - 1.0f;
}

bool MockPzemSensor::begin() {
    if (!validate_config()) {
        initialized_ = false;
        last_error_ = SensorError::INVALID_CONFIG;
        return false;
    }
    initialized_ = true;
    last_error_ = SensorError::NONE;
    return true;
}

bool MockPzemSensor::is_available() const {
    return initialized_;
}

SensorError MockPzemSensor::last_error() const {
    return last_error_;
}

const char* MockPzemSensor::source_name() const {
    return "firmware_mock";
}

void MockPzemSensor::set_appliance_on(bool is_on) {
    config_.appliance_on = is_on;
}

bool MockPzemSensor::is_appliance_on() const {
    return config_.appliance_on;
}

float MockPzemSensor::accumulated_energy_kwh() const {
    return energy_kwh_;
}

bool MockPzemSensor::read(
    EnergyMeasurement& out,
    unsigned long elapsed_ms,
    const char* iso_timestamp
) {
    if (!initialized_) {
        last_error_ = SensorError::NOT_INITIALIZED;
        return false;
    }

    const float voltage =
        config_.nominal_voltage_v + (next_unit_float() * config_.voltage_variation_v);
    const float frequency =
        config_.nominal_frequency_hz + (next_unit_float() * config_.frequency_variation_hz);

    float power_factor = 0.0f;
    float current = 0.0f;
    float active_power = 0.0f;

    if (config_.appliance_on) {
        power_factor = clamp_float(
            config_.nominal_power_factor + (next_unit_float() * config_.pf_variation),
            0.01f,
            1.0f
        );
        const float target_power =
            config_.nominal_power_w * (1.0f + (next_unit_float() * config_.power_variation_pct));
        current = target_power / (voltage * power_factor);
        active_power = voltage * current * power_factor;
    }

    if (has_previous_reading_ &&
        elapsed_ms > 0UL &&
        elapsed_ms <= config_.max_integration_gap_ms) {
        const float avg_power_w = (last_power_w_ + active_power) / 2.0f;
        const float elapsed_hours = static_cast<float>(elapsed_ms) / 3600000.0f;
        const float delta_kwh = (avg_power_w * elapsed_hours) / 1000.0f;
        if (delta_kwh > 0.0f) {
            energy_kwh_ += delta_kwh;
        }
    }

    has_previous_reading_ = true;
    last_power_w_ = active_power;

    EnergyMeasurement::copy_string(out.device_id, sizeof(out.device_id), config_.device_id);
    EnergyMeasurement::copy_string(
        out.timestamp,
        sizeof(out.timestamp),
        iso_timestamp != nullptr ? iso_timestamp : ""
    );
    out.voltage_v = voltage;
    out.current_a = current;
    out.active_power_w = active_power;
    out.energy_kwh = energy_kwh_;
    out.power_factor = power_factor;
    out.frequency_hz = frequency;
    EnergyMeasurement::copy_string(
        out.appliance_status,
        sizeof(out.appliance_status),
        config_.appliance_on ? "ON" : "OFF"
    );
    EnergyMeasurement::copy_string(out.source, sizeof(out.source), source_name());

    if (!out.is_valid()) {
        last_error_ = SensorError::INVALID_READING;
        return false;
    }

    last_error_ = SensorError::NONE;
    return true;
}
