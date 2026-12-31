# =================
# ==== IMPORTS ====
# =================

from typing import Any

# Options

CALCULATION_VERSION = "1"

ZONE_DEFINITIONS = {
    "run_vma": {
        "method": "VMA percentages converted to running speed",
        "unit": "km/h",
        "zones": [
            ("Z1", "Recovery", 0.00, 0.70),
            ("Z2", "Easy endurance", 0.70, 0.80),
            ("Z3", "Aerobic endurance", 0.80, 0.85),
            ("Z4", "Threshold development", 0.85, 0.90),
            ("Z5", "High intensity", 0.90, 1.00),
            ("Z6", "Above VMA", 1.00, None),
        ],
    },
    "run_lthr": {
        "method": "Friel heart-rate zones based on LTHR",
        "unit": "bpm",
        "zones": [
            ("Z1", "Recovery", 0.00, 0.85),
            ("Z2", "Aerobic", 0.85, 0.90),
            ("Z3", "Tempo", 0.90, 0.95),
            ("Z4", "Threshold", 0.95, 1.00),
            ("Z5a", "Above threshold", 1.00, 1.03),
            ("Z5b", "High intensity", 1.03, 1.06),
            ("Z5c", "Very high intensity", 1.06, None),
        ],
    },
    "bike_ftp": {
        "method": "Coggan power zones based on FTP",
        "unit": "W",
        "zones": [
            ("Z1", "Active recovery", 0.00, 0.55),
            ("Z2", "Endurance", 0.55, 0.75),
            ("Z3", "Tempo", 0.75, 0.90),
            ("Z4", "Threshold", 0.90, 1.05),
            ("Z5", "VO2 max", 1.05, 1.20),
            ("Z6", "Anaerobic capacity", 1.20, 1.50),
            ("Z7", "Neuromuscular power", 1.50, None),
        ],
    },
    "swim_css": {
        "method": "CSS pace zones using seconds per 100 metres",
        "unit": "s/100m",
        "zones": [
            ("Z1", "Easy endurance", 15.0, None),
            ("Z2", "Aerobic endurance", 5.0, 15.0),
            ("Z3", "CSS pace", -5.0, 5.0),
            ("Z4", "Above CSS", -15.0, -5.0),
            ("Z5", "High intensity", None, -15.0),
        ],
    },
}


# ===================
# ==== FUNCTIONS ====
# ===================

def calculate_zones(test_type: str, reference_value: float) -> list[dict[str, Any]]:
    definition = ZONE_DEFINITIONS.get(test_type)
    if definition is None:
        raise ValueError(f"Unsupported test type: {test_type}")

    zones = []

    for index, (code, name, lower_factor, upper_factor) in enumerate(
        definition["zones"]
    ):
        if test_type == "swim_css":
            lower_bound = (
                reference_value + lower_factor
                if lower_factor is not None
                else None
            )
            upper_bound = (
                reference_value + upper_factor
                if upper_factor is not None
                else None
            )
        else:
            lower_bound = (
                reference_value * lower_factor
                if lower_factor is not None
                else None
            )
            upper_bound = (
                reference_value * upper_factor
                if upper_factor is not None
                else None
            )

        zones.append(
            {
                "code": code,
                "name": name,
                "sort_order": index,
                "lower_bound": lower_bound,
                "upper_bound": upper_bound,
                "unit": definition["unit"],
            }
        )

    return zones


def get_calculation_method(test_type: str) -> str:
    return ZONE_DEFINITIONS[test_type]["method"]
