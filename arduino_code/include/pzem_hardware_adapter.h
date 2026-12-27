/**
 * @file pzem_hardware_adapter.h
 * @brief Future physical PZEM-004T V3 adapter placeholder.
 *
 * Physical ESP32 and PZEM-004T V3 hardware are NOT currently available.
 * This placeholder intentionally reports HARDWARE_UNAVAILABLE instead of
 * returning fabricated readings labeled as "hardware".
 *
 * Planned Hardware Integration:
 *   - UART2 via HardwareSerial(2) on ESP32 (GPIO16 RX2, GPIO17 TX2)
 *   - Baud rate: 9600 bps, SERIAL_8N1 (Modbus-RTU)
 *   - Verify 5V vs 3.3V TTL logic-level compatibility before connecting
 *   - Wrap an opto-isolated PZEM-004T V3 library call inside begin()/read()
 *
 * Author: Akash Das
 */

#ifndef PZEM_HARDWARE_ADAPTER_H
#define PZEM_HARDWARE_ADAPTER_H

#include "energy_sensor_interface.h"

class Pzem004tV3Adapter : public IEnergySensor {
public:
    explicit Pzem004tV3Adapter(const char* device_id = "esp32-node-01")
        : device_id_(device_id),
          last_error_(SensorError::HARDWARE_UNAVAILABLE) {}

    bool begin() override {
        // Real UART2 / Modbus-RTU initialization will be implemented when
        // physical ESP32 and PZEM-004T V3 hardware are connected and verified.
        last_error_ = SensorError::HARDWARE_UNAVAILABLE;
        return false;
    }

    bool is_available() const override {
        return false;
    }

    bool read(
        EnergyMeasurement& out,
        unsigned long elapsed_ms,
        const char* iso_timestamp
    ) override {
        (void)elapsed_ms;
        EnergyMeasurement::copy_string(out.device_id, sizeof(out.device_id), device_id_);
        EnergyMeasurement::copy_string(out.timestamp, sizeof(out.timestamp), iso_timestamp);
        EnergyMeasurement::copy_string(out.source, sizeof(out.source), source_name());
        last_error_ = SensorError::HARDWARE_UNAVAILABLE;
        return false;
    }

    SensorError last_error() const override {
        return last_error_;
    }

    const char* source_name() const override {
        return "hardware";
    }

private:
    const char* device_id_;
    SensorError last_error_;
};

#endif // PZEM_HARDWARE_ADAPTER_H
