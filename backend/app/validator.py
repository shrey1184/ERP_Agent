"""Template-driven validation. The ERP template JSON is the single source of truth."""
import re
from datetime import datetime

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
DATE_FORMATS = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y")


def _transform(value: str, name: str | None) -> str:
    if name == "upper":
        return value.upper()
    if name == "phone_in":
        digits = re.sub(r"\D", "", value)
        return digits[-10:] if len(digits) > 10 else digits
    return value


def _parse_date(value: str) -> str | None:
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _issue(f: dict, code: str, message: str) -> dict:
    return {"field": f["name"], "code": code, "message": message, "hint": f.get("hint", "")}


def validate(data: dict, template: dict) -> tuple[dict, list[dict]]:
    """Returns (normalised_data, issues). Never raises on bad input."""
    clean: dict = {}
    issues: list[dict] = []

    for f in template["fields"]:
        name, label = f["name"], f.get("label", f["name"])
        raw = data.get(name)
        if raw is None or str(raw).strip() == "":
            if f.get("required"):
                issues.append(_issue(f, "MISSING_REQUIRED", f"{label} is missing"))
            continue

        value = _transform(str(raw).strip(), f.get("transform"))
        clean[name] = value  # keep even if invalid so humans can see what was sent

        if f.get("type") == "email" and not EMAIL_RE.match(value):
            issues.append(_issue(f, "INVALID_FORMAT", f"{label} is not a valid email address"))
        elif f.get("type") == "date":
            iso = _parse_date(value)
            if iso is None:
                issues.append(_issue(f, "INVALID_FORMAT", f"{label} is not a valid date"))
            else:
                clean[name] = iso
        elif f.get("enum") and value not in f["enum"]:
            issues.append(_issue(f, "INVALID_ENUM", f"{label} must be one of {', '.join(f['enum'])}"))
        elif f.get("pattern") and not re.match(f["pattern"], value):
            issues.append(_issue(f, "INVALID_FORMAT", f"{label} has an invalid format"))
        elif f.get("min_len") and len(value) < f["min_len"]:
            issues.append(_issue(f, "INVALID_FORMAT", f"{label} is too short"))

    return clean, issues
