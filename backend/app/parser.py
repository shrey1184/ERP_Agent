"""Email/file -> candidate field dicts. Deterministic first, LLM only as fallback."""
import csv
import datetime as dt
import io
import json
import re

from .email_io import InboundEmail
from .headers import match_headers, match_one
from .llm import llm_extract

QUOTE_CUT = re.compile(r"^(on .+ wrote:|-{2,}\s*original message|from:\s.+)$", re.I)
LINE_RE = re.compile(r"^\s*([A-Za-z][\w \-/]*?)\s*[:=]\s*(.+?)\s*$")


def _norm(key: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", key.strip().lower()).strip("_")


def alias_map(template: dict) -> dict[str, str]:
    m: dict[str, str] = {}
    for f in template["fields"]:
        for k in [f["name"], f.get("label", ""), *f.get("aliases", [])]:
            if k:
                m[_norm(k)] = f["name"]
    return m


def _from_body(text: str, amap: dict) -> dict:
    out: dict = {}
    for line in text.splitlines():
        if QUOTE_CUT.match(line.strip()):
            break  # everything below is the quoted thread
        if line.lstrip().startswith(">"):
            continue
        m = LINE_RE.match(line)
        field = match_one(m.group(1), amap) if m else None
        if field:
            out[field] = m.group(2)
    return out


def parse_text(text: str, template: dict) -> dict:
    return _from_body(text, alias_map(template))


def _cell(v) -> str:
    if isinstance(v, float) and v.is_integer():
        return str(int(v))               # excel stores 462011 as 462011.0
    if isinstance(v, (dt.datetime, dt.date)):
        return v.date().isoformat() if isinstance(v, dt.datetime) else v.isoformat()
    return str(v).strip()


def _row_to_fields(row: dict, amap: dict) -> dict:
    mapping = match_headers([str(k) for k in row if k is not None], amap)
    return {mapping[str(k)]: _cell(v) for k, v in row.items() if str(k) in mapping and v not in (None, "")}


def rows_from_file(name: str, payload: bytes, amap: dict) -> list[dict]:
    """One dict of template fields per data row. Empty list if unreadable."""
    lower = name.lower()
    try:
        if lower.endswith(".csv"):
            raw = list(csv.DictReader(io.StringIO(payload.decode("utf-8-sig"))))
        elif lower.endswith(".json"):
            data = json.loads(payload)
            raw = data if isinstance(data, list) else [data]
        elif lower.endswith(".xlsx"):
            from openpyxl import load_workbook

            rows = list(load_workbook(io.BytesIO(payload), read_only=True, data_only=True).active.iter_rows(values_only=True))
            raw = [dict(zip(rows[0], r)) for r in rows[1:]] if len(rows) >= 2 else []
        else:
            return []
    except Exception:
        return []
    return [f for f in (_row_to_fields(r, amap) for r in raw if isinstance(r, dict)) if f]


def extract_fields(mail: InboundEmail, template: dict) -> dict:
    amap = alias_map(template)
    fields = _from_body(mail.body, amap)
    for name, payload in mail.attachments:
        rows = rows_from_file(name, payload, amap)
        for k, v in (rows[0] if rows else {}).items():   # an email = one case; use the Import page for bulk
            fields.setdefault(k, v)
    if len(fields) < 2:  # nothing structured found -> try the LLM (no-op if disabled)
        for k, v in llm_extract(mail.body, template).items():
            fields.setdefault(k, v)
    return fields
