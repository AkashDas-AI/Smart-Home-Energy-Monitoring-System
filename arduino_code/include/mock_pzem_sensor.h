/**
 * @file mock_pzem_sensor.h
 * @brief Hardware-independent mock adapter simulating a PZEM-004T V3 module.
 *
 * Emits synthetic readings tagged with source = "firmware_mock".
 * This adapter is distinct from:
 *   - Python virtual simulation (source = "simulation")
 *   - Future physical PZEM-004T V3 hardware (source = "hardware")
 *
 * Author: Akash Das
 */

#ifndef MOCK_PZEM_SENSOR_H
#define MOCK_PZEM_SENSOR_H

#include <cstdint>

#include "energy_sensor_interface.h"

struct MockPzemConfig {
    const char* device_id;
    float nominal_voltage_v;
    float voltage_variation_v;
    float nominal_power_w;
    float power_variation_pct;
    float nominal_power_factor;
    float pf_variation;
    float nominal_frequency_hz;
    float frequency_variation_hz;
    unsigned long max_integration_gap_ms;
    std::uint32_t random_seed;
    bool appliance_on;

    MockPzemConfig()
        : device_id("esp32-mock-node-01"),
          nominal_voltage_v(230.0f),
          voltage_variation_v(2.5f),
          nominal_power_w(1200.0f),
          power_variation_pct(0.05f),
          nominal_power_factor(0.92f),
          pf_variation(0.02f),
          nominal_frequency_hz(50.0f),
          frequency_variation_hz(0.15f),
          max_integration_gap_ms(60000UL),
          random_seed(42U),
          appliance_on(true) {}
};

class MockPzemSensor : public IEnergySensor {
public:
    explicit MockPzemSensor(const MockPzemConfig& config = MockPzemConfig());

    bool begin() override;
    bool is_available() const override;
    bool read(
        EnergyMeasurement& out,
        unsigned long elapsed_ms,
        const char* iso_timestamp
    ) override;
    SensorError last_error() const override;
    const char* source_name() const override;

    void set_appliance_on(bool is_on);
    bool is_appliance_on() const;
    float accumulated_energy_kwh() const;

private:
    bool validate_config() const;
    float next_unit_float(); // Returns value in [-1.0f, 1.0f]

    MockPzemConfig config_;
    bool initialized_;
    bool has_previous_reading_;
    float energy_kwh_;
    float last_power_w_;
    std::uint32_t rng_state_;
    SensorError last_error_;
};

#endif // MOCK_PZEM_SENSOR_H
