"""Weekly AI answer review for the marketing director.

    python3 run_brief.py <export_folder> [--out DIR] [--base P1 --current P2 | --recent 28] [--topic "Coordinated outfits"]

Reads one export folder, checks it, computes the data dictionary's measures,
ranks topics by the size of the adverse move for the owned brand, and writes:
  brief.html    the one-page brief for the weekly meeting
  evidence.csv  every current-window answer naming the owned brand in the chosen topic
  ranking.csv   all topics with their signals
  metrics.json  every number in the brief, for checking
Standard library only (Python 3.9+).
"""
import argparse
import csv
import json
import os
import sys
import time

from aeo import analysis as A
from aeo.load import Export
from aeo.render import brief


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("export")
    ap.add_argument("--out", default="output")
    ap.add_argument("--base", default="Period 1", help="baseline window: Period 1, P1, Month 3, M3 or YYYY-MM-DD:YYYY-MM-DD")
    ap.add_argument("--current", default="Period 2", help="current window, same forms as --base")
    ap.add_argument("--recent", type=int, help="compare the latest N days with the N days before (overrides --base/--current)")
    ap.add_argument("--topic", help="pin the investigated topic instead of taking the top-ranked one")
    ap.add_argument("--appendix", action="store_true", help="add the detailed evidence and data-health tables to the brief")
    a = ap.parse_args(argv)

    t0 = time.time()
    ex = Export(a.export)
    print(f"Loaded {ex.unique:,} unique answers ({ex.raw_rows:,} rows) in {time.time() - t0:.0f}s", file=sys.stderr)
    if a.recent:
        base, cur = A.recent_windows(ex, a.recent)
    else:
        base, cur = A.window(ex, a.base), A.window(ex, a.current)

    ranked = A.rank_topics(ex, base, cur)
    topics = [s["topic"] for s in ranked]
    if a.topic:
        if a.topic not in topics:
            raise SystemExit(f"Unknown topic {a.topic!r}. Topics: {', '.join(sorted(topics))}")
        topic, chosen = a.topic, "pinned"
    else:
        topic, chosen = topics[0], "ranked"
    sig = next(s for s in ranked if s["topic"] == topic)
    dive = A.deep_dive(ex, topic, base, cur, sig)
    health = A.data_health(ex, base, cur)
    head = A.headline(ex, base, cur)

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "brief.html"), "w", encoding="utf-8") as f:
        f.write(brief(ex, base, cur, head, ranked, dive, health, chosen, appendix=a.appendix))
    ev = dive["evidence"]
    if ev:
        with open(os.path.join(a.out, "evidence.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(ev[0]))
            w.writeheader()
            w.writerows(ev)
    flat = [{k: v for k, v in s.items() if k != "moves"} | {f"move_{k}": v for k, v in s["moves"].items()} for s in ranked]
    with open(os.path.join(a.out, "ranking.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(flat[0]))
        w.writeheader()
        w.writerows(flat)
    dive_out = {k: v for k, v in dive.items() if k not in ("evidence",)}
    with open(os.path.join(a.out, "metrics.json"), "w", encoding="utf-8") as f:
        json.dump({"base": base, "current": cur, "topic": topic, "chosen_by": chosen, "headline": head,
                   "ranking": ranked, "deep_dive": dive_out, "data_health": health}, f, indent=1, default=str)
    print(f"Topic: {topic} ({chosen}). Wrote brief.html, evidence.csv ({len(ev):,} rows), ranking.csv, metrics.json to {a.out} in {time.time() - t0:.0f}s", file=sys.stderr)


if __name__ == "__main__":
    main()
