# Backend Services (`backend/`)

- **Author:** Akash Das
- **Status:** Folder initialized (backend implementation deferred to Phases 3–9)

## Structure
- `mqtt/` — Eclipse Mosquitto MQTT subscriber, publisher, and payload validation.
- `calculations/` — Active power, kWh accumulation, and electricity cost estimation modules.
- `alerts/` — High-consumption, spike, and voltage threshold detection engine.
- `database/` — SQLite schema management, persistence repository, and query helpers.

See [docs/SYSTEM_ARCHITECTURE.md](../docs/SYSTEM_ARCHITECTURE.md) for module responsibilities.
