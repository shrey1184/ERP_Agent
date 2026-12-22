"""What the dashboard should show for one case, built entirely from the templates."""
from . import batch, masterdata
from .models import Submission
from .template import get_template


def _table(title: str, columns: list[str], rows: list[list], bad: list | None = None) -> dict:
    return {"title": title, "columns": columns, "rows": rows, "bad": bad or []}   # bad: [row, column] cells


def title(sub: Submission) -> str:
    return sub.data.get("branch_name") or sub.data.get("branch_id") or "Unnamed branch"


def build(sub: Submission) -> dict:
    out = {"emails_sent": len(sub.outbound_ids), "problems": [i["message"] for i in sub.issues]}
    if not batch.is_batch(sub):
        rows, bad = [], []
        for f in get_template()["fields"]:
            value = sub.data.get(f["name"], "")
            problem = "; ".join(i["message"] for i in sub.issues if i["field"] == f["name"])
            if problem:
                bad.append([len(rows), 2])
            rows.append([f.get("label", f["name"]), value or "-", problem or ("OK" if value else "Not provided")])
        return {**out, "kind": "branch", "tables": [_table("Branch data", ["Field", "Value received", "Result"], rows, bad)]}

    if sub.data.get("records"):
        header = masterdata.spec()["columns"]
        tables = [_table("Staged records", header, [[r.get(c, "") for c in header] for r in sub.data["records"]])]
    else:
        tables = []
        for kind, file in sub.data["files"].items():
            names = [r["Field"] for r in masterdata.spec()["fields"] if r["File"] == kind]
            wrong = {(i.get("row"), i["field"]) for i in sub.issues if i.get("file") == file["name"]}
            rows = [[r["_row"], *(r.get(n, "") for n in names)] for r in file["rows"]]
            bad = [[y, x] for y, r in enumerate(file["rows"])
                   for x, n in enumerate(names, 1) if (r["_row"], n) in wrong]
            tables.append(_table(file["name"], ["Row", *names], rows, bad))
    return {**out, "kind": "batch", "tables": tables}
