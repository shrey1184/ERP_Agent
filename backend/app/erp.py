"""ERP client. `mock` = in-memory fake. `live` = HTTP; adapt the two calls below to your ERP's real API."""
from dataclasses import dataclass, field

import httpx

from .config import settings

_MASTER: dict[str, dict] = {"BR0001": {"branch_id": "BR0001"}}  # pretend this one already exists
_STAGING: dict[str, dict] = {}


def reset_mock() -> None:
    _MASTER.clear()
    _MASTER["BR0001"] = {"branch_id": "BR0001"}
    _STAGING.clear()


@dataclass
class ErpResult:
    ok: bool
    record: dict = field(default_factory=dict)
    issues: list[dict] = field(default_factory=list)


def _rejected(field_name: str, message: str) -> ErpResult:
    return ErpResult(False, issues=[{"field": field_name, "code": "ERP_REJECTED", "message": message, "hint": ""}])


def stage_branch(data: dict) -> ErpResult:
    if settings.erp_mode == "mock":
        if data["branch_id"] in _MASTER:
            return _rejected("branch_id", "This Branch ID already exists in the ERP. Please send a new one")
        _STAGING[data["branch_id"]] = dict(data)
        return ErpResult(True, record=dict(data))

    r = httpx.post(
        f"{settings.erp_base_url}/branches/staging",
        json=data,
        headers={"Authorization": f"Bearer {settings.erp_api_key}"},
        timeout=30,
    )
    if r.status_code == 422:  # assumed shape: {"errors": [{"field": "...", "message": "..."}]}
        errs = r.json().get("errors", [])
        return ErpResult(False, issues=[
            {"field": e.get("field", "branch_id"), "code": "ERP_REJECTED", "message": e.get("message", "Rejected"), "hint": ""}
            for e in errs
        ])
    r.raise_for_status()
    return ErpResult(True, record=r.json().get("record", data))


def stage_batch(ref: str, records: list[dict]) -> str:
    if settings.erp_mode != "mock":
        raise NotImplementedError("Employee staging is not connected to a real ERP yet")
    _STAGING[f"batch:{ref}"] = {"records": records}
    return f"STG-{ref}"


def commit_branch(branch_id: str) -> str:
    if settings.erp_mode == "mock":
        _MASTER[branch_id] = _STAGING.pop(branch_id)
        return f"ERP-{branch_id}"
    r = httpx.post(
        f"{settings.erp_base_url}/branches/{branch_id}/commit",
        headers={"Authorization": f"Bearer {settings.erp_api_key}"},
        timeout=30,
    )
    r.raise_for_status()
    return r.json().get("erp_ref", branch_id)
