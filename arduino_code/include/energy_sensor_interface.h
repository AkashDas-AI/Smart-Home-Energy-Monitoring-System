/**
 * @file energy_sensor_interface.h
 * @brief Hardware-independent abstract interface for energy measurement sensors.
 *
 * Allows seamless replacement of MockPzemSensor with Pzem004tV3Adapter
 * without altering the core firmware loop.
 *
 * Author: Akash Das
 */

#ifndef ENERGY_SENSOR_INTERFACE_H
#define ENERGY_SENSOR_INTERFACE_H

#include "energy_measurement.h"

class IEnergySensor {
public:
    virtual ~IEnergySensor() = default;

    /** Initialize the sensor adapter. Returns true on success. */
    virtual bool begin() = 0;

    /** Return true if the sensor adapter is initialized and available. */
    virtual bool is_available() const = 0;

    /**
     * Acquire one electrical measurement.
     *
     * @param out            Output measurement struct populated on success.
     * @param elapsed_ms     Elapsed milliseconds since the previous sample.
     * @param iso_timestamp  Optional ISO 8601 UTC timestamp string (may be nullptr).
     * @return true if a valid measurement was acquired, false otherwise.
     */
    virtual bool read(
        EnergyMeasurement& out,
        unsigned long elapsed_ms,
        const char* iso_timestamp
    ) = 0;

    /** Return the most recent error code reported by the adapter. */
    virtual SensorError last_error() const = 0;

    /** Return the explicit measurement source identifier. */
    virtual const char* source_name() const = 0;
};

#endif // ENERGY_SENSOR_INTERFACE_H
