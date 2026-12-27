/**
 * @file esp32_config.h
 * @brief Planned future physical ESP32 + PZEM-004T V3 configuration constants.
 *
 * NOTE: Physical ESP32 and PZEM-004T V3 hardware are NOT currently available.
 * These settings represent the proposed physical implementation plan only and
 * have NOT been verified against live hardware or AC mains.
 *
 * Author: Akash Das
 */

#ifndef ESP32_CONFIG_H
#define ESP32_CONFIG_H

namespace Esp32Config {
    // Device Identification (physical hardware node)
    static constexpr const char* HARDWARE_DEVICE_ID = "esp32-node-01";
    static constexpr const char* MOCK_DEVICE_ID     = "esp32-mock-node-01";

    // Proposed UART2 Interface for PZEM-004T V3 (verify PCB TTL level before wiring!)
    static constexpr int PZEM_UART_NUM = 2;      // ESP32 HardwareSerial(2)
    static constexpr int PZEM_RX_PIN   = 16;     // GPIO16 (RX2) <- PZEM TX (use level shifter if 5V TTL)
    static constexpr int PZEM_TX_PIN   = 17;     // GPIO17 (TX2) -> PZEM RX
    static constexpr unsigned long PZEM_BAUD_RATE = 9600UL; // Modbus-RTU 8N1

    // Sampling & Energy Integration Timing
    static constexpr unsigned long SAMPLE_INTERVAL_MS     = 2000UL;
    static constexpr unsigned long MAX_INTEGRATION_GAP_MS = 60000UL;

    // Planned Hardware Error Handling
    static constexpr unsigned char MAX_CONSECUTIVE_READ_ERRORS = 5;
    static constexpr unsigned long RETRY_DELAY_MS              = 500UL;
} // namespace Esp32Config

#endif // ESP32_CONFIG_H
