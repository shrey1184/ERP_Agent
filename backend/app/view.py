"""What the dashboard should show for one case, built entirely from the templates."""
from . import batch, masterdata
from .models import Submission
from .template import get_template


def _table(title: str, columns: list[str], rows: list[list]) -> dict:
    return {"title": title, "columns": columns, "rows": rows}


def build(sub: Submission) -> dict:
    out = {"emails_sent": len(sub.outbound_ids), "problems": [i["message"] for i in sub.issues]}
    if not batch.is_batch(sub):
        rows = []
        for f in get_template()["fields"]:
            value = sub.data.get(f["name"], "")
            problem = "; ".join(i["message"] for i in sub.issues if i["field"] == f["name"])
            rows.append([f.get("label", f["name"]), value or "-", problem or ("OK" if value else "Not provided")])
        return {**out, "kind": "branch", "tables": [_table("Branch data", ["Field", "Value received", "Result"], rows)]}

    if sub.data.get("records"):
        header = masterdata.spec()["columns"]
        tables = [_table("Staged records", header, [[r.get(c, "") for c in header] for r in sub.data["records"]])]
    else:
        tables = []
        for kind, file in sub.data["files"].items():
            names = [r["Field"] for r in masterdata.spec()["fields"] if r["File"] == kind]
            tables.append(_table(file["name"], ["Row", *names],
                                 [[r["_row"], *(r.get(n, "") for n in names)] for r in file["rows"]]))
    return {**out, "kind": "batch", "tables": tables}
