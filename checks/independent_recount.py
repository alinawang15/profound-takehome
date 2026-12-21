"""Independent recount of the README's headline numbers, straight from the raw export.

    python3 checks/independent_recount.py "<export folder>" sample_output/metrics.json

This script deliberately shares no code with the tool (it imports nothing from
aeo/). It re-implements deduplication, period assignment and each formula from
the data dictionary on its own, then compares its results with the tool's
metrics.json. If the tool had a bug in loading, deduplication, dating or a
formula, the two would disagree. Exits with status 1 on any mismatch.

Numbers checked (Period 1 vs Period 2):
  1. Coordinated outfits: negative share of Meridian Motion mentions
  2. Studio equipment: share of answers citing Meridian Motion's own site
  3. Overall Meridian Motion visibility (pooled)
  4. Like-for-like (matched cell) visibility change and number of cells
"""
import json
import os
import sys
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo

TOLERANCE = 0.01  # percentage points


def main(folder, metrics_path):
    j = lambda f: json.load(open(os.path.join(folder, f), encoding="utf-8"))
    manifest = j("dataset_manifest.json")
    periods = {w["name"]: (w["start"], w["end"]) for w in manifest["comparison_periods"]}
    topic_of = {p["prompt_id"]: p["topic"] for p in j("prompts.json")}
    brands = j("brands.json")
    own = next(b["brand"] for b in brands if b["owned"])
    own_domains = {d for b in brands if b["owned"] for d in b["domains"]}
    ny = ZoneInfo("America/New_York")

    def period(ts):
        d = datetime.fromisoformat(ts).astimezone(ny).date().isoformat()
        for name, (start, end) in periods.items():
            if start <= d <= end:
                return name
        return None

    # Counters, keyed by period name.
    co_mentions, co_negative = defaultdict(int), defaultdict(int)      # 1
    se_answers, se_owned_cited = defaultdict(int), defaultdict(int)     # 2
    all_answers, all_named = defaultdict(int), defaultdict(int)         # 3
    cells = defaultdict(lambda: defaultdict(lambda: [0, 0]))            # 4: period -> (prompt, engine, country) -> [named, answers]

    seen = set()
    with open(os.path.join(folder, "answers.jsonl"), encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            if r["answer_id"] in seen:          # deduplicate by answer_id
                continue
            seen.add(r["answer_id"])
            if r["status"] != "success":        # errors are not brand absence
                continue
            per = period(r["observed_at"])
            if per is None:
                continue
            topic = topic_of[r["prompt_id"]]
            named = [m for m in r["mentions"] if m["brand"] == own]
            hosts = {c["url"].split("/")[2] for c in r["citations"]}

            all_answers[per] += 1
            all_named[per] += bool(named)
            cell = cells[per][(r["prompt_id"], r["model_id"], r["country"])]
            cell[0] += bool(named)
            cell[1] += 1
            if topic == "Coordinated outfits":
                co_mentions[per] += len(named)
                co_negative[per] += sum(m["sentiment"] == "negative" for m in named)
            if topic == "Studio equipment":
                se_answers[per] += 1
                se_owned_cited[per] += bool(hosts & own_domains)

    p1, p2 = "Period 1", "Period 2"
    pct = lambda n, d: 100.0 * n / d
    both = [k for k in cells[p1] if k in cells[p2]]
    m1 = 100.0 * sum(cells[p1][k][0] / cells[p1][k][1] for k in both) / len(both)
    m2 = 100.0 * sum(cells[p2][k][0] / cells[p2][k][1] for k in both) / len(both)

    mine = {
        "Coordinated outfits negative share, P1": pct(co_negative[p1], co_mentions[p1]),
        "Coordinated outfits negative share, P2": pct(co_negative[p2], co_mentions[p2]),
        "Studio equipment own-site citation, P1": pct(se_owned_cited[p1], se_answers[p1]),
        "Studio equipment own-site citation, P2": pct(se_owned_cited[p2], se_answers[p2]),
        "Overall visibility, P1": pct(all_named[p1], all_answers[p1]),
        "Overall visibility, P2": pct(all_named[p2], all_answers[p2]),
        "Like-for-like visibility change": m2 - m1,
        "Like-for-like cells": len(both),
    }

    tool = json.load(open(metrics_path, encoding="utf-8"))
    rank = {s["topic"]: s for s in tool["ranking"]}
    theirs = {
        "Coordinated outfits negative share, P1": rank["Coordinated outfits"]["negative_rate_base"],
        "Coordinated outfits negative share, P2": rank["Coordinated outfits"]["negative_rate_current"],
        "Studio equipment own-site citation, P1": rank["Studio equipment"]["citation_coverage_base"],
        "Studio equipment own-site citation, P2": rank["Studio equipment"]["citation_coverage_current"],
        "Overall visibility, P1": tool["headline"]["base"]["visibility"],
        "Overall visibility, P2": tool["headline"]["current"]["visibility"],
        "Like-for-like visibility change": tool["data_health"]["matched"]["change"],
        "Like-for-like cells": tool["data_health"]["matched"]["cells"],
    }

    print(f"Unique answers read: {len(seen):,}\n")
    print(f"{'Number':42} {'Recount':>10} {'Tool':>10}  Result")
    bad = 0
    for k, v in mine.items():
        t = theirs[k]
        ok = abs(v - t) <= TOLERANCE
        bad += not ok
        fmt = (lambda x: f"{x:,}") if k.endswith("cells") else (lambda x: f"{x:.3f}")
        print(f"{k:42} {fmt(v):>10} {fmt(t):>10}  {'match' if ok else 'MISMATCH'}")
    print("\nAll numbers match." if not bad else f"\n{bad} number(s) do not match.")
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2]))
