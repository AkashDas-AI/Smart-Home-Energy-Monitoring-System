"""SQLite database foundation package (Phase 9 Task 2).

Exports path configuration, connection management, versioned schema/migration
helpers, integrity check, initialization API, and repository Protocol contracts.
Importing this package never creates a database file.

Author: Akash Das
"""

from backend.database.coordinator import (
    PersistenceCoordinator,
    PersistenceCycleResult,
)
from backend.database.database import (
    DB_PATH_ENV_VAR,
    DEFAULT_BUSY_TIMEOUT_MS,
    DEFAULT_DB_RELATIVE_PATH,
    DEFAULT_TIMEOUT_S,
    DatabaseError,
    connect_sqlite,
    managed_connection,
    resolve_database_path,
)
from backend.database.interfaces import (
    AlertRepository,
    CostRepository,
    EnergyRepository,
    MeasurementRepository,
    PowerRepository,
)
from backend.database.repositories import (
    RepositoryError,
    SqliteAlertRepository,
    SqliteCostRepository,
    SqliteEnergyRepository,
    SqliteMeasurementRepository,
    SqlitePowerRepository,
    compute_tariff_hash,
)
from backend.database.schema import (
    CURRENT_SCHEMA_VERSION,
    SCHEMA_MIGRATIONS,
    apply_migrations,
    get_schema_version,
    initialize_database,
    verify_integrity,
)

__all__ = [
    "CURRENT_SCHEMA_VERSION",
    "DB_PATH_ENV_VAR",
    "DEFAULT_BUSY_TIMEOUT_MS",
    "DEFAULT_DB_RELATIVE_PATH",
    "DEFAULT_TIMEOUT_S",
    "SCHEMA_MIGRATIONS",
    "AlertRepository",
    "CostRepository",
    "DatabaseError",
    "EnergyRepository",
    "MeasurementRepository",
    "PersistenceCoordinator",
    "PersistenceCycleResult",
    "PowerRepository",
    "RepositoryError",
    "SqliteAlertRepository",
    "SqliteCostRepository",
    "SqliteEnergyRepository",
    "SqliteMeasurementRepository",
    "SqlitePowerRepository",
    "apply_migrations",
    "compute_tariff_hash",
    "connect_sqlite",
    "get_schema_version",
    "initialize_database",
    "managed_connection",
    "resolve_database_path",
    "verify_integrity",
]
