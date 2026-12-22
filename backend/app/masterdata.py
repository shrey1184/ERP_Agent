"""Three-file master data: read, validate against erp_template1.xlsx, assemble.

Field rules, reference lists, severities, fix texts and output columns come from the workbook.
The logic of the cross-file rules (R-X01..R-X06) lives in cross_checks() below.
"""
import datetime as dt
import difflib
import io
import re
from functools import lru_cache
from pathlib import Path

from openpyxl import Workbook, load_workbook

from .config import settings
from .headers import match_headers, norm

KINDS = ("core", "branches", "designations")
MAX_ROWS = 5000
# Output column (header of the 'ERP Template' sheet) -> (file, field)
COLUMNS = {
    "Employee ID": ("core", "emp_id"), "Salutation": ("designations", "salutation"),
    "First Name": ("core", "first_name"), "Last Name": ("core", "last_name"),
    "Email": ("core", "email"), "Phone": ("core", "phone"),
    "University Code": ("core", "university_code"), "Department ID": ("core", "dept_id"),
    "Department Name": ("core", "dept_name"), "Branch ID": ("core", "branch_id"),
    "Branch Name": ("branches", "branch_name"),
    "Designation Code": ("designations", "designation_code"),
    "Designation": ("designations", "designation_name"), "Joining Date": ("core", "joining_date"),
}


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, dt.datetime):
        return v.date().isoformat()
    return str(v).strip()


def _sheet(ws) -> tuple[list[str], list[dict]]:
    it = ws.iter_rows(values_only=True)
    header = [_cell(h) for h in next(it, [])]
    rows = []
    for number, values in enumerate(it, 2):
        row = {h: _cell(v) for h, v in zip(header, values) if h}
        if any(row.values()):
            rows.append({**row, "_row": number})
            if len(rows) > MAX_ROWS:
                raise ValueError(f"More than {MAX_ROWS} rows in one file")
    return [h for h in header if h], rows


@lru_cache
def spec() -> dict:
    path = Path(settings.template_path).with_name("erp_template1.xlsx")
    wb = load_workbook(path, data_only=True)
    return {
        "fields": _sheet(wb["Field Rules"])[1],
        "cross": {r["Rule ID"]: r for r in _sheet(wb["Cross-File Rules"])[1]},
        "refs": {n: _sheet(wb[n])[1] for n in wb.sheetnames if n.startswith("Ref_")},
        "columns": _sheet(wb["ERP Template"])[0],
    }


def _alias_map(kind: str) -> dict[str, str]:
    """Names and aliases for one file, from the 'Field' and 'Aliases' columns of Field Rules."""
    out = {}
    for rule in spec()["fields"]:
        if rule["File"] == kind:
            for name in [rule["Field"], *rule.get("Aliases", "").split(",")]:
                if norm(name):
                    out[norm(name)] = rule["Field"]
    return out


def read_file(name: str, payload: bytes) -> tuple[str, dict] | None:
    """(kind, {name, columns, rows, renamed}) if this is one of the three files, else None."""
    if not name.lower().endswith(".xlsx"):
        return None
    try:
        wb = load_workbook(io.BytesIO(payload), read_only=True, data_only=True)
        header = [_cell(h) for h in next(wb.active.iter_rows(values_only=True), [])]
    except Exception:
        return None
    for kind in ("designations", "core", "branches"):
        mapping = match_headers([h for h in header if h], _alias_map(kind))
        found = set(mapping.values())
        if ((kind == "designations" and {"emp_id", "designation_code"} <= found)
                or (kind == "core" and {"emp_id", "first_name"} <= found)
                or (kind == "branches" and {"branch_id", "dept_id"} <= found and "emp_id" not in map(norm, header))):
            break
    else:
        return None
    columns, rows = _sheet(wb.active)
    rows = [{mapping.get(k, k): v for k, v in r.items()} for r in rows]
    renamed = {h: f for h, f in mapping.items() if h != f}
    return kind, {"name": name, "columns": [mapping.get(c, c) for c in columns], "rows": rows, "renamed": renamed}


def _issue(rule: str, file: dict, row: dict | None, field: str, problem: str) -> dict:
    info = spec()["cross"].get(rule, {})
    where = f"{file['name']}" + (f" row {row['_row']}" if row else "")
    return {
        "code": rule, "field": field, "file": file["name"], "row": row["_row"] if row else None,
        "record": (row or {}).get("emp_id") or (row or {}).get("branch_id", ""),
        "value": (row or {}).get(field, ""), "problem": problem,
        "message": f"{where}: {problem}", "hint": info.get("Suggested fix", ""),
    }


def field_checks(files: dict) -> list[dict]:
    out = []
    for kind in KINDS:
        file = files[kind]
        for rule in (r for r in spec()["fields"] if r["File"] == kind):
            name = rule["Field"]
            if name not in file["columns"]:
                out.append(_issue("R-F01", file, None, name, f"column '{name}' is missing"))
                continue
            seen: set[str] = set()
            allowed = None
            if rule["Reference"]:
                sheet, column = rule["Reference"].split(".")
                allowed = [r[column] for r in spec()["refs"][sheet]]
            for row in file["rows"]:
                value = row.get(name, "")
                if not value:
                    if rule["Required"] == "Y":
                        out.append(_issue("R-REQ", file, row, name, f"{name} is blank"))
                    continue
                if rule["Type"] == "date":
                    try:
                        if dt.date.fromisoformat(value) > dt.date.today():
                            out.append(_issue("R-DATE", file, row, name, f"{name} {value} is in the future"))
                    except ValueError:
                        out.append(_issue("R-DATE", file, row, name, f"{name} '{value}' is not a date"))
                if rule["Pattern"] and not re.fullmatch(rule["Pattern"], value):
                    out.append(_issue("R-FMT", file, row, name, f"{name} '{value}' has the wrong format"))
                elif allowed is not None and value not in allowed:
                    close = difflib.get_close_matches(value, allowed, 2)
                    tip = f" (closest: {', '.join(close)})" if close else ""
                    out.append(_issue("R-REF", file, row, name, f"{name} '{value}' is not in the list{tip}"))
                if rule["Unique"] == "Y":
                    if value in seen:
                        out.append(_issue("R-UNQ", file, row, name, f"{name} '{value}' appears more than once"))
                    seen.add(value)
    return out


def cross_checks(files: dict) -> list[dict]:
    core, branches, desig = (files[k] for k in KINDS)
    refs = spec()["refs"]
    dept = {r["dept_id"]: r["dept_name"] for r in refs["Ref_Departments"]}
    title = {r["designation_code"]: r["designation_name"] for r in refs["Ref_Designations"]}
    branch = {r.get("branch_id"): r for r in branches["rows"]}
    employee = {r.get("emp_id"): r for r in core["rows"]}
    with_designation = {r.get("emp_id") for r in desig["rows"]}
    out = []
    for r in core["rows"]:
        b = branch.get(r.get("branch_id"))
        if r.get("branch_id") and b is None:
            out.append(_issue("R-X01", core, r, "branch_id", f"branch {r['branch_id']} is not in {branches['name']}"))
        elif b and r.get("dept_id") != b.get("dept_id"):
            out.append(_issue("R-X02", core, r, "dept_id",
                              f"department {r.get('dept_id')} but branch {b['branch_id']} belongs to {b.get('dept_id')}"))
        if r.get("dept_id") in dept and r.get("dept_name") and r["dept_name"] != dept[r["dept_id"]]:
            out.append(_issue("R-X03", core, r, "dept_name", f"dept_name should be '{dept[r['dept_id']]}'"))
        if r.get("emp_id") and r["emp_id"] not in with_designation:
            out.append(_issue("R-X04", core, r, "emp_id", f"{r['emp_id']} has no designation row"))
    for r in desig["rows"]:
        e = employee.get(r.get("emp_id"))
        if r.get("emp_id") and e is None:
            out.append(_issue("R-X04", desig, r, "emp_id", f"{r['emp_id']} is not in {core['name']}"))
        elif e and r.get("dept_id") != e.get("dept_id"):
            out.append(_issue("R-X05", desig, r, "dept_id",
                              f"department {r.get('dept_id')} but the employee is in {e.get('dept_id')}"))
        code = r.get("designation_code")
        if code in title and r.get("designation_name") and r["designation_name"] != title[code]:
            out.append(_issue("R-X06", desig, r, "designation_name", f"designation_name should be '{title[code]}'"))
    return out


def validate_files(files: dict) -> list[dict]:
    return field_checks(files) + cross_checks(files)


def assemble(files: dict) -> list[dict]:
    """One record per employee, in ERP Template columns. Call only when there are no issues."""
    branch = {r["branch_id"]: r for r in files["branches"]["rows"]}
    desig = {r["emp_id"]: r for r in files["designations"]["rows"]}
    out = []
    for e in files["core"]["rows"]:
        source = {"core": e, "branches": branch[e["branch_id"]], "designations": desig[e["emp_id"]]}
        out.append({c: source[COLUMNS[c][0]].get(COLUMNS[c][1], "") for c in spec()["columns"]})
    return out


def to_xlsx(header: list[str], rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    for values in [header, *rows]:
        ws.append(values)
        for c in ws[ws.max_row]:
            if isinstance(c.value, str):
                c.data_type = "s"   # client text must never run as a formula
    for column in ws.columns:
        ws.column_dimensions[column[0].column_letter].width = min(60, 2 + max(len(str(c.value or "")) for c in column))
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
