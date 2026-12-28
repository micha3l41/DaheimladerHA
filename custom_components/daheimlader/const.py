"""Constants for the DaheimLader integration."""

DOMAIN = "daheimlader"

MANUFACTURER = "DaheimLaden GmbH"
MODEL = "DaheimLader Touch PRO"

DEFAULT_PORT = 502
UNIT_ID = 255

DEFAULT_SCAN_INTERVAL = 10
MIN_SCAN_INTERVAL = 5
MAX_SCAN_INTERVAL = 300

# The wallbox accepts a new current limit at most every 4 seconds.
CURRENT_WRITE_INTERVAL = 4.0
# Give the wallbox time to act on a command before reading it back.
REFRESH_DELAY = 2.0

FALLBACK_MIN_CURRENT = 6.0
FALLBACK_MAX_CURRENT = 16.0

REG_STATE = 0
REG_CABLE = 2
REG_ERROR = 4
REG_CURRENT_L1 = 6
REG_CURRENT_L2 = 8
REG_CURRENT_L3 = 10
REG_POWER = 12
REG_POWER_L1 = 16
REG_POWER_L2 = 20
REG_POWER_L3 = 24
REG_ENERGY_TOTAL = 28
REG_MAX_CURRENT = 32
REG_MIN_CURRENT = 34
REG_CABLE_MAX_CURRENT = 36
REG_SERIAL = 38
REG_CARD_ID = 54
REG_SESSION_ENERGY = 72
REG_SESSION_TIME = 78
REG_CURRENT_LIMIT = 91
REG_MODE = 93
REG_COMMAND = 95
REG_VOLTAGE_L1 = 109
REG_VOLTAGE_L2 = 111
REG_VOLTAGE_L3 = 113
REG_PHASES = 184
REG_PHASE_COMMAND = 186
REG_PHASE_SWITCH_STATE = 188

COMMAND_START = 1
COMMAND_STOP = 2

PHASE_SWITCH_ACTIVE = 1

STATE_READY = 3
STATE_CHARGING = 4

STATES = {
    1: "standby",
    2: "connected",
    3: "ready",
    4: "charging",
    5: "start_failed",
    6: "finished",
    7: "system_error",
    8: "scheduled",
    9: "firmware_upgrade",
    10: "powering_on",
}

ERRORS = {
    0: "none",
    11: "cp_voltage",
    12: "emergency_stop",
    13: "undervoltage",
    14: "overvoltage",
    15: "overtemperature",
    16: "meter",
    17: "leakage",
    18: "short_circuit",
    19: "overcurrent",
    21: "vehicle_not_charging",
    22: "vehicle_not_recognized",
    23: "relay_stuck",
    24: "leakage_tester",
    25: "pe_fault",
    26: "start_failed",
}

MODE_PLUG_AND_CHARGE = 0
MODE_AUTHENTICATION = 1
MODES = {
    MODE_PLUG_AND_CHARGE: "plug_and_charge",
    MODE_AUTHENTICATION: "authentication",
}
PHASES = {1: "single_phase", 3: "three_phase"}
PHASE_SWITCH_STATES = {0: "standby", 1: "switching", 2: "completed"}

# Entry data: set once the initial charging mode has been applied.
DATA_INITIALIZED = "initialized"
# Entry data: present while surplus charging is on, holds the settings to restore.
DATA_SURPLUS_RESTORE = "surplus_restore"

# Surplus charging
CONF_GRID_SENSOR = "grid_sensor"
CONF_GRID_INVERTED = "grid_inverted"
CONF_EXPORT_SENSOR = "export_sensor"
CONF_SOLAR_SENSOR = "solar_sensor"
SURPLUS_SENSORS = (CONF_GRID_SENSOR, CONF_EXPORT_SENSOR, CONF_SOLAR_SENSOR)
CONF_START_DELAY = "start_delay"
CONF_STOP_DELAY = "stop_delay"

DEFAULT_START_DELAY = 2
DEFAULT_STOP_DELAY = 5
MIN_DELAY = 1
MAX_DELAY = 60

# Vehicle and meters need time to follow a new current limit.
SURPLUS_ADJUST_INTERVAL = 30.0
NOMINAL_VOLTAGE = 230.0
# Phases below this current are regarded as unused by the vehicle.
ACTIVE_PHASE_CURRENT = 1.0
# States with a connected vehicle in which charging can be started.
STARTABLE_STATES = (2, 5, 6)
