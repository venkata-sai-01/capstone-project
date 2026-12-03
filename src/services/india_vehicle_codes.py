import csv
import re
import unicodedata
from pathlib import Path
from typing import Dict, Optional, TypedDict


REGISTRATION_PLATE_PATTERN = re.compile(
    r"(?P<state>[A-Z]{2})[ -]?(?P<rto>\d{2})[ -]?"
    r"(?P<series>[A-Z]{1,3})[ -]?(?P<number>\d{4})"
)
_NAME_PUNCTUATION = {"'", "\u2019", "-", "\u2010", "\u2011", "\u2013", "."}


STATE_CODES: Dict[str, str] = {
    "AN": "Andaman and Nicobar Islands",
    "AP": "Andhra Pradesh",
    "AR": "Arunachal Pradesh",
    "AS": "Assam",
    "BR": "Bihar",
    "CG": "Chhattisgarh",
    "CH": "Chandigarh",
    "DD": "Dadra and Nagar Haveli and Daman and Diu",
    "DL": "Delhi",
    "GA": "Goa",
    "GJ": "Gujarat",
    "HP": "Himachal Pradesh",
    "HR": "Haryana",
    "JH": "Jharkhand",
    "JK": "Jammu and Kashmir",
    "KA": "Karnataka",
    "KL": "Kerala",
    "LA": "Ladakh",
    "LD": "Lakshadweep",
    "MH": "Maharashtra",
    "ML": "Meghalaya",
    "MN": "Manipur",
    "MP": "Madhya Pradesh",
    "MZ": "Mizoram",
    "NL": "Nagaland",
    "OD": "Odisha",
    "PB": "Punjab",
    "PY": "Puducherry",
    "RJ": "Rajasthan",
    "SK": "Sikkim",
    "TG": "Telangana",
    "TN": "Tamil Nadu",
    "TR": "Tripura",
    "UP": "Uttar Pradesh",
    "UK": "Uttarakhand",
    "WB": "West Bengal",
}

STATE_TYPES: Dict[str, str] = {
    code: "union_territory"
    for code in ("AN", "CH", "DD", "DL", "JK", "LA", "LD", "PY")
}
STATE_TYPES.update({code: "state" for code in STATE_CODES if code not in STATE_TYPES})

LEGACY_STATE_CODES: Dict[str, str] = {
    "DN": "DD",
    "OR": "OD",
    "TS": "TG",
    "UA": "UK",
}


class VehicleCodeInfo(TypedDict):
    state_code: str
    state_name: str
    state_type: str
    district_code: str
    rto_code: str
    rto_area: Optional[str]


class RegistrationPlateInfo(TypedDict):
    plate: str
    state_code: str
    state_name: str
    rto_code: str
    rto_area: Optional[str]
    rto_code_known: bool
    series: str
    registration_number: str


def _load_rto_codes() -> Dict[str, str]:
    csv_path = Path(__file__).resolve().parents[2] / "data" / "india_rto_codes.csv"
    rto_codes: Dict[str, str] = {}
    with csv_path.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            raw_code = row.get("RegNo", "").strip().upper()
            match = re.fullmatch(r"([A-Z]{2})(\d{2})", raw_code)
            if match is None:
                continue
            prefix, number = match.groups()
            canonical_prefix = LEGACY_STATE_CODES.get(prefix, prefix)
            if canonical_prefix not in STATE_CODES:
                continue
            area = row.get("Place", "").strip()
            if not area:
                continue
            code = f"{prefix}{number}"
            rto_codes[code] = area
            if prefix in ("OR", "UA"):
                rto_codes[f"{canonical_prefix}{number}"] = area
    return rto_codes


RTO_CODES = _load_rto_codes()


def parse_indian_registration_plate(raw_plate: str) -> Optional[RegistrationPlateInfo]:
    """Parse a complete Indian registration mark and resolve its state/RTO code."""
    if not isinstance(raw_plate, str):
        return None

    match = REGISTRATION_PLATE_PATTERN.fullmatch(raw_plate.strip().upper())
    if match is None:
        return None

    groups = match.groupdict()
    normalized = (
        f"{groups['state']}{groups['rto']}"
        f"{groups['series']}{groups['number']}"
    )
    raw_state_code = groups["state"]
    state_code = LEGACY_STATE_CODES.get(raw_state_code, raw_state_code)
    state_name = STATE_CODES.get(state_code)
    if state_name is None:
        return None

    rto_code = f"{raw_state_code}{groups['rto']}"
    canonical_rto_code = f"{state_code}{groups['rto']}"
    rto_area = RTO_CODES.get(rto_code) or RTO_CODES.get(canonical_rto_code)
    return {
        "plate": normalized,
        "state_code": raw_state_code,
        "state_name": state_name,
        "rto_code": rto_code,
        "rto_area": rto_area,
        "rto_code_known": rto_area is not None,
        "series": groups["series"],
        "registration_number": groups["number"],
    }


def validate_driver_name(raw_name: str) -> Dict[str, object]:
    """Check a driver's name's text format; this does not verify identity."""
    if not isinstance(raw_name, str):
        return {"valid": False, "reason": "Name must be text."}
    if any(unicodedata.category(character).startswith("C") for character in raw_name):
        return {"valid": False, "reason": "Control and formatting characters are not allowed."}

    normalized = unicodedata.normalize("NFC", " ".join(raw_name.split()))
    if not normalized:
        return {"valid": False, "reason": "Name is required."}
    if len(normalized) > 100:
        return {"valid": False, "reason": "Name must be 100 characters or fewer."}

    letter_count = 0
    for token in normalized.split(" "):
        if not token:
            return {"valid": False, "reason": "Name contains invalid spacing."}
        for index, character in enumerate(token):
            if unicodedata.category(character).startswith("L"):
                letter_count += 1
                continue
            if character not in _NAME_PUNCTUATION:
                return {
                    "valid": False,
                    "reason": "Use letters, spaces, apostrophes, periods, or hyphens only.",
                }
            if index == 0 or (
                index == len(token) - 1 and character != "."
            ):
                return {"valid": False, "reason": "Punctuation must be within a name."}
            if index > 0 and token[index - 1] in _NAME_PUNCTUATION:
                return {"valid": False, "reason": "Adjacent punctuation is not allowed."}

    if letter_count < 2:
        return {"valid": False, "reason": "Name must contain at least two letters."}
    return {"valid": True, "normalized_name": normalized}


def lookup_indian_vehicle_code(raw_plate: str) -> Optional[VehicleCodeInfo]:
    normalized = re.sub(r"[\s-]", "", raw_plate).upper()
    match = re.match(r"^([A-Z]{2})(\d{2})", normalized)
    if match is None:
        return None

    raw_state_code, rto_number = match.groups()
    state_code = LEGACY_STATE_CODES.get(raw_state_code, raw_state_code)
    state_name = STATE_CODES.get(state_code)
    if state_name is None:
        return None

    rto_code = f"{raw_state_code}{rto_number}"
    return {
        "state_code": raw_state_code,
        "state_name": state_name,
        "state_type": STATE_TYPES[state_code],
        "district_code": f"{raw_state_code} {rto_number}",
        "rto_code": rto_code,
        "rto_area": RTO_CODES.get(rto_code) or RTO_CODES.get(f"{state_code}{rto_number}"),
    }
