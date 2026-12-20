"""Read an answer export folder, deduplicate it, join it to the collection plan
and record data-quality checks. Standard library only."""
import hashlib
import json
import os
from collections import Counter

def to_new_york_date(ts):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    return datetime.fromisoformat(ts).astimezone(ZoneInfo("America/New_York")).date().isoformat()


class Export:
    """Everything the analysis needs from one export folder."""

    def __init__(self, folder):
        self.folder = folder
        j = lambda f: json.load(open(os.path.join(folder, f), encoding="utf-8"))
        self.manifest = j("dataset_manifest.json")
        self.prompts = {p["prompt_id"]: p for p in j("prompts.json")}
        self.tags = {t["tag_id"]: t for t in j("tags.json")}
        self.brands = j("brands.json")
        self.models = {m["model_id"]: m["model"] for m in j("models.json")}
        self.sources = {s["domain"]: s for s in j("sources.json")}
        self.owned = next(b["brand"] for b in self.brands if b["owned"])
        self.brand_names = [b["brand"] for b in self.brands]
        self.brand_domains = {d: b["brand"] for b in self.brands for d in b["domains"]}
        self.owned_domains = {d for b in self.brands if b["owned"] for d in b["domains"]}
        self.checks = []
        self._checksums()
        self._plan(j("collection_plan.json"))
        self._answers()

    # ---- prompt metadata -------------------------------------------------
    def tag(self, prompt_id, dimension):
        for t in self.prompts[prompt_id]["tags"]:
            if self.tags[t]["dimension"] == dimension:
                return t
        return None

    def topic(self, prompt_id):
        return self.prompts[prompt_id]["topic"]

    def query_type(self, prompt_id):
        return "Branded" if self.tag(prompt_id, "query_type") == "query_branded" else "Unbranded"

    # ---- checks ----------------------------------------------------------
    def _check(self, name, ok, detail):
        self.checks.append({"check": name, "status": "pass" if ok is True else ("warn" if ok is None else "fail"), "detail": detail})

    def _checksums(self):
        path = os.path.join(self.folder, "checksums.json")
        if not os.path.exists(path):
            self._check("File checksums", None, "checksums.json not supplied; skipped")
            return
        bad = []
        for name, digest in json.load(open(path)).items():
            h = hashlib.sha256()
            with open(os.path.join(self.folder, name), "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            if h.hexdigest() != digest:
                bad.append(name)
        self._check("File checksums", not bad, "all files match" if not bad else "mismatch: " + ", ".join(bad))

    def _plan(self, plan):
        self.planned = set()
        for e in plan:
            for pid in e["prompt_ids"]:
                self.planned.add((e["date"], e["country"], self.models[e["model_id"]], pid))
        outside = sum(1 for d, _, _, p in self.planned
                      if not (self.prompts[p]["active_from"] <= d <= self.prompts[p]["active_through"]))
        self._check("Plan respects prompt active dates", outside == 0, f"{outside:,} planned keys outside a prompt's active dates")

    def _answers(self):
        start, end = self.manifest["start_date"], self.manifest["end_date"]
        seen = {}
        self.answers = []
        raw = differing = unplanned = out_of_range = bad_offset = 0
        offsets = Counter()
        with open(os.path.join(self.folder, "answers.jsonl"), "rb") as f:
            while True:
                off = f.tell()
                line = f.readline()
                if not line:
                    break
                if not line.strip():
                    continue
                raw += 1
                r = json.loads(line)
                aid = r["answer_id"]
                h = hashlib.md5(line.strip()).digest()
                if aid in seen:
                    differing += seen[aid] != h
                    continue
                seen[aid] = h
                ts = r["observed_at"]
                offsets[ts[19:]] += 1
                # America/New_York calendar date. Timestamps already in -04:00 (EDT) use
                # their date part; any other offset is converted and counted.
                d = ts[:10]
                if ts[19:] != "-04:00":
                    bad_offset += 1
                    d = to_new_york_date(ts)
                a = {"id": aid, "p": r["prompt_id"], "c": r["country"], "m": r["model"], "d": d,
                     "ok": r["status"] == "success", "err": r["error_code"], "off": off}
                if a["ok"]:
                    a["men"] = {x["brand"]: (x["position"], x["sentiment"], x["theme"]) for x in r["mentions"]}
                    a["cit"] = [x["url"] for x in r["citations"]]
                if (d, a["c"], a["m"], a["p"]) not in self.planned:
                    unplanned += 1
                if not (start <= d <= end):
                    out_of_range += 1
                self.answers.append(a)
        self.raw_rows = raw
        self.unique = len(self.answers)
        observed = {(a["d"], a["c"], a["m"], a["p"]) for a in self.answers}
        self.missing_keys = self.planned - observed
        self._check("Duplicate export rows", differing == 0,
                    f"{raw - self.unique:,} duplicate rows removed (raw {raw:,}, unique {self.unique:,}); {differing} duplicates differed from their first copy")
        self._check("Observations match the plan", unplanned == 0, f"{unplanned:,} answers with no planned key")
        self._check("Observations inside the date range", out_of_range == 0, f"{out_of_range:,} answers outside {start} to {end}")
        self._check("Timestamps convert to New York dates", True if bad_offset == 0 else None,
                    "all offsets -04:00 (EDT)" if bad_offset == 0 else f"{bad_offset:,} timestamps had other offsets and were converted")

    def text(self, answer):
        """Re-read one answer's full record from disk (kept out of memory)."""
        if not hasattr(self, "_fh"):
            self._fh = open(os.path.join(self.folder, "answers.jsonl"), "rb")
        self._fh.seek(answer["off"])
        return json.loads(self._fh.readline())
