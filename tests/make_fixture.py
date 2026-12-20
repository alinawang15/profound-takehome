"""Writes a tiny hand-checkable export into tests/fixture/. Run by the tests."""
import json, os
D = os.path.join(os.path.dirname(__file__), "fixture")

def build():
    os.makedirs(D, exist_ok=True)
    w = lambda n, o: json.dump(o, open(os.path.join(D, n), "w"))
    w("dataset_manifest.json", {"start_date": "2026-01-01", "end_date": "2026-01-04", "timezone": "America/New_York",
        "comparison_periods": [{"name": "Period 1", "start": "2026-01-01", "end": "2026-01-02"}, {"name": "Period 2", "start": "2026-01-03", "end": "2026-01-04"}],
        "monthly_windows": [{"name": "Month 1", "start": "2026-01-01", "end": "2026-01-02"}, {"name": "Month 2", "start": "2026-01-03", "end": "2026-01-04"}]})
    tags = [{"tag_id": t, "label": t, "dimension": d} for t, d in [("budget_value", "budget"), ("use_studio", "use_case"), ("need_fit", "need"), ("query_branded", "query_type"), ("query_unbranded", "query_type")]]
    w("tags.json", tags)
    w("prompts.json", [
        {"prompt_id": "p1", "topic": "Leggings", "prompt": "q1", "intent": "x", "persona": "x", "tags": ["budget_value", "use_studio", "need_fit", "query_unbranded"], "language": "en", "active_from": "2026-01-01", "active_through": "2026-01-04"},
        {"prompt_id": "p2", "topic": "Socks", "prompt": "q2", "intent": "x", "persona": "x", "tags": ["budget_value", "use_studio", "need_fit", "query_branded"], "language": "en", "active_from": "2026-01-01", "active_through": "2026-01-04"}])
    w("brands.json", [{"brand_id": "b1", "brand": "Own", "owned": True, "domains": ["own.example"]}, {"brand_id": "b2", "brand": "Rival", "owned": False, "domains": ["rival.example"]}])
    w("models.json", [{"model_id": "e1", "model": "EngA"}, {"model_id": "e2", "model": "EngB"}])
    w("sources.json", [{"domain": "own.example", "source_type": "owned", "brand": "Own"}, {"domain": "rival.example", "source_type": "competitor", "brand": "Rival"}, {"domain": "forum.example", "source_type": "community", "brand": None}])
    plan = [{"date": d, "country": "US", "model_id": m, "prompt_ids": ["p1", "p2"]} for d in ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"] for m in ["e1", "e2"]]
    w("collection_plan.json", plan)  # 16 planned keys
    def ans(i, p, m, d, ok=True, men=(), cit=()):
        return {"answer_id": f"a{i}", "prompt_id": p, "country": "US", "model": {"e1": "EngA", "e2": "EngB"}[m], "model_id": m,
                "observed_at": f"{d}T12:00:00-04:00", "status": "success" if ok else "error", "error_code": None if ok else "timeout",
                "response_text": None if not ok else "\n".join(f"{x[1]}. {x[0]} line" for x in men),
                "mentions": None if not ok else [{"brand": b, "position": pos, "sentiment": s, "theme": "fit"} for b, pos, s in men],
                "citations": None if not ok else [{"url": f"https://{u}/x/1"} for u in cit]}
    A = [
        # Period 1, p1: EngA day1 Own pos1 positive cites own twice; EngB day1 Rival only
        ans(1, "p1", "e1", "2026-01-01", men=[("Own", 1, "positive"), ("Rival", 2, "neutral")], cit=["own.example", "own.example", "forum.example"]),
        ans(2, "p1", "e2", "2026-01-01", men=[("Rival", 1, "positive")], cit=["rival.example"]),
        ans(3, "p2", "e1", "2026-01-01", ok=False),
        ans(4, "p2", "e2", "2026-01-01", men=[], cit=[]),
        ans(5, "p1", "e1", "2026-01-02", men=[("Own", 2, "negative"), ("Rival", 1, "positive")], cit=["forum.example"]),
        # day 2: p1/e2, p2/e1, p2/e2 missing
        # Period 2
        ans(6, "p1", "e1", "2026-01-03", men=[("Own", 1, "negative")], cit=["forum.example"]),
        ans(7, "p1", "e2", "2026-01-03", men=[("Own", 3, "negative"), ("Rival", 1, "positive")], cit=[]),
        ans(8, "p2", "e1", "2026-01-03", men=[("Own", 1, "positive")], cit=["own.example"]),
        ans(9, "p2", "e2", "2026-01-04", ok=False),
        ans(10, "p1", "e1", "2026-01-04", men=[], cit=[]),
    ]
    with open(os.path.join(D, "answers.jsonl"), "w") as f:
        for a in A + [A[0], A[5]]:  # two exact duplicate rows
            f.write(json.dumps(a) + "\n")
    return D

if __name__ == "__main__":
    print(build())
