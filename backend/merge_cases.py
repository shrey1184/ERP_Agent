"""One-time clean-up of duplicate open cases.

    python merge_cases.py            # show what would be merged
    python merge_cases.py --apply    # merge, revalidate, stage (and continue the normal workflow)
"""
import sys

from app.db import SessionLocal
from app.matching import merge_cases, open_cases, same_branch
from app.orchestrator import run_safe


def main(apply: bool) -> None:
    with SessionLocal() as db:
        cases = open_cases(db)
        done: set[int] = set()
        for i, target in enumerate(cases):
            if target.id in done:
                continue
            combined, matches = dict(target.data), []
            for other in cases[i + 1:]:
                if other.id not in done and other.client_email == target.client_email \
                        and same_branch(combined, other.data):
                    matches.append(other)
                    combined.update(other.data)
                    done.add(other.id)
            if not matches:
                continue
            print(f"REF-{target.ref} <- " + ", ".join(f"REF-{m.ref}" for m in matches))
            if apply:
                for m in matches:
                    merge_cases(db, target, m)
                run_safe(db, target)
                print(f"  result: {target.status}, {len(target.issues)} issue(s)")
        if not done:
            print("No duplicate open cases found.")
        elif not apply:
            print("Nothing changed. Run again with --apply to merge.")


if __name__ == "__main__":
    main("--apply" in sys.argv)
