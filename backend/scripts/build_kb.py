"""Rebuild data/knowledge_base_combined.csv = the team's original articles + the Milestone 3 articles.
    python -m scripts.build_kb        then        python -m scripts.build_index
The team's original rows keep their IDs. Their categories are normalised to the 7 ticket categories.
"""
import re
from pathlib import Path

import pandas as pd

from scripts.kb_articles import ARTICLES

CSV = Path(__file__).resolve().parents[1] / "data" / "knowledge_base_combined.csv"
FIX = {"Password Reset Problems": "Access", "VPN Connection Failure": "VPN", "VPN Slow Performance": "VPN", "Computer Running Slowly": "Hardware"}
LEGACY = {"Login": "Access", "Performance": "Hardware"}


def main() -> int:
    df = pd.read_csv(CSV)
    base = df[df["document_id"].str.match(r"^DOC0(0[1-9]|1\d|2[0-2])$")].copy()  # DOC001..DOC022 are the original rows
    base["category"] = [FIX.get(t, LEGACY.get(c, c)) for t, c in zip(base["title"], base["category"])]
    have = {t.lower() for t in base["title"]}
    rows, n = [], 22
    for cat, items in ARTICLES.items():
        for title, source, steps in items:
            if title.lower() in have:
                continue
            n += 1
            rows.append({"chunk_id": f"DOC{n:03d}_CHUNK001", "document_id": f"DOC{n:03d}", "title": title, "category": cat,
                         "content": "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1)), "source": source})
    out = pd.concat([base, pd.DataFrame(rows)], ignore_index=True)
    assert out["chunk_id"].is_unique and out["title"].str.lower().is_unique
    assert all(re.match(r"^1\. ", c) for c in out["content"])
    out.to_csv(CSV, index=False)
    print(f"{len(out)} articles written ({len(base)} original + {len(rows)} new). By category:")
    print(out["category"].value_counts().to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
