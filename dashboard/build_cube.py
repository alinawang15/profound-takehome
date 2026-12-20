"""Build the AEO dashboard cube from a Meridian Motion export folder.

Usage: python3 -I build_cube.py <export_folder> <out.json>

One row per (month window, engine, country, prompt). Every count is additive,
so the dashboard can filter and re-aggregate any metric in the data dictionary.
Rules applied: deduplicate by answer_id; dates are America/New_York calendar
dates (all timestamps carry -04:00 in this window); planned keys come from
collection_plan.json; brand visibility counts a brand once per answer; citation
references include repeated URLs; unique occurrences dedupe (answer, URL).
"""
import json, sys, os, collections

src, out_path = sys.argv[1], sys.argv[2]
load = lambda f: json.load(open(os.path.join(src, f)))
prompts = {p["prompt_id"]: p for p in load("prompts.json")}
tags = {t["tag_id"]: t for t in load("tags.json")}
brands = load("brands.json")
models = {m["model_id"]: m["model"] for m in load("models.json")}
sources = load("sources.json")
manifest = load("dataset_manifest.json")
windows = manifest["monthly_windows"]
B = [b["brand"] for b in brands]
OWNED_DOMAINS = {d for b in brands if b["owned"] for d in b["domains"]}
BRAND_DOMAIN = {d: b["brand"] for b in brands for d in b["domains"]}
DOMAINS = [s["domain"] for s in sources]

def month(d):
    for i, w in enumerate(windows):
        if w["start"] <= d <= w["end"]:
            return i + 1
    return None

COLS = (["month", "engine", "country", "prompt_id", "topic", "query_type", "budget", "use_case", "need", "intent",
         "planned", "observed", "success", "errors", "err_timeout", "err_upstream", "err_failed", "total_mentions"]
        + [f"{k}_{i}" for i in range(1, len(B) + 1) for k in ("m", "possum", "first", "pos", "neg", "citedans")]
        + ["cit_refs", "uniq_occ", "any_cited", "owned_cited", "owned_refs"]
        + [f"d_{i}" for i in range(1, len(DOMAINS) + 1)])
ZERO = len(COLS) - 10
cube = collections.defaultdict(lambda: [0] * ZERO)
ix = {c: i - 10 for i, c in enumerate(COLS) if i >= 10}

def key(d, country, model_id, pid):
    return (month(d), models[model_id], country, pid)

for e in load("collection_plan.json"):
    for pid in e["prompt_ids"]:
        cube[key(e["date"], e["country"], e["model_id"], pid)][ix["planned"]] += 1

seen = set()
raw = 0
for line in open(os.path.join(src, "answers.jsonl")):
    raw += 1
    r = json.loads(line)
    if r["answer_id"] in seen:
        continue
    seen.add(r["answer_id"])
    v = cube[key(r["observed_at"][:10], r["country"], r["model_id"], r["prompt_id"])]
    v[ix["observed"]] += 1
    if r["status"] != "success":
        v[ix["errors"]] += 1
        code = {"timeout": "err_timeout", "upstream_unavailable": "err_upstream", "collection_failed": "err_failed"}[r["error_code"]]
        v[ix[code]] += 1
        continue
    v[ix["success"]] += 1
    v[ix["total_mentions"]] += len(r["mentions"])
    for m in r["mentions"]:
        i = B.index(m["brand"]) + 1
        v[ix[f"m_{i}"]] += 1
        v[ix[f"possum_{i}"]] += m["position"]
        v[ix[f"first_{i}"]] += m["position"] == 1
        v[ix[f"pos_{i}"]] += m["sentiment"] == "positive"
        v[ix[f"neg_{i}"]] += m["sentiment"] == "negative"
    hosts = [c["url"].split("/")[2] for c in r["citations"]]
    v[ix["cit_refs"]] += len(hosts)
    v[ix["uniq_occ"]] += len({c["url"] for c in r["citations"]})
    v[ix["any_cited"]] += bool(hosts)
    v[ix["owned_cited"]] += any(h in OWNED_DOMAINS for h in hosts)
    v[ix["owned_refs"]] += sum(h in OWNED_DOMAINS for h in hosts)
    for b in {BRAND_DOMAIN[h] for h in hosts if h in BRAND_DOMAIN}:
        v[ix[f"citedans_{B.index(b) + 1}"]] += 1
    for h in hosts:
        v[ix[f"d_{DOMAINS.index(h) + 1}"]] += 1

rows = []
for (mo, eng, country, pid), v in sorted(cube.items()):
    p = prompts[pid]
    t = {tags[x]["dimension"]: x for x in p["tags"]}
    rows.append([mo, eng, country, pid, p["topic"], "Branded" if t["query_type"] == "query_branded" else "Unbranded",
                 tags[t["budget"]]["label"], tags[t["use_case"]]["label"], tags[t["need"]]["label"], p["intent"]] + v)

out = {
    "columns": COLS,
    "rows": rows,
    "brands": B,
    "owned_brand": [b["brand"] for b in brands if b["owned"]][0],
    "domains": [{"col": f"d_{i + 1}", "domain": s["domain"], "source_type": s["source_type"]} for i, s in enumerate(sources)],
    "windows": windows,
    "meta": [
        {"label": "build_cube.py", "value": open(__file__).read(), "type": "code", "lang": "python"},
        {"label": "Input", "value": "answers.jsonl (%d raw rows, %d unique answers), collection_plan.json, prompts.json, tags.json, brands.json, models.json, sources.json" % (raw, len(seen))},
    ],
}
json.dump(out, open(out_path, "w"), separators=(",", ":"))
print(len(rows), "rows", os.path.getsize(out_path), "bytes")
