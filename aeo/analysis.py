"""Windows, topic ranking, the deep dive on one topic, and data health."""
import re
from collections import Counter, defaultdict
from datetime import date, timedelta

from . import metrics as M


# ---- windows ---------------------------------------------------------------
def window(ex, spec):
    """'Period 1', 'P1', 'Month 3', 'M3' or 'YYYY-MM-DD:YYYY-MM-DD' -> (label, start, end)."""
    named = {w["name"]: w for w in ex.manifest["comparison_periods"] + ex.manifest["monthly_windows"]}
    alias = {"P" + n.split()[-1]: n for n in named if n.startswith("Period")}
    alias.update({"M" + n.split()[-1]: n for n in named if n.startswith("Month")})
    name = alias.get(spec.upper(), spec) if spec.upper() in alias else spec
    if name in named:
        w = named[name]
        return (f"{w['name']} ({w['start']} to {w['end']})", w["start"], w["end"])
    m = re.fullmatch(r"(\d{4}-\d{2}-\d{2}):(\d{4}-\d{2}-\d{2})", spec)
    if not m:
        raise SystemExit(f"Unknown window {spec!r}. Use a manifest name (Period 1, Month 3), P1/M3, or start:end dates.")
    return (f"{m[1]} to {m[2]}", m[1], m[2])


def recent_windows(ex, days):
    end = date.fromisoformat(ex.manifest["end_date"])
    cs, be = end - timedelta(days=days - 1), end - timedelta(days=days)
    bs = be - timedelta(days=days - 1)
    return ((f"Previous {days} days ({bs} to {be})", bs.isoformat(), be.isoformat()),
            (f"Latest {days} days ({cs} to {end})", cs.isoformat(), end.isoformat()))


def in_window(rows, w):
    return [r for r in rows if w[1] <= r["d"] <= w[2]]


def planned_count(ex, w, keep=lambda d, c, m, p: True):
    return sum(1 for (d, c, m, p) in ex.planned if w[1] <= d <= w[2] and keep(d, c, m, p))


# ---- topic ranking -----------------------------------------------------------
SIGNALS = {
    "visibility": "visibility down like for like",
    "negative": "negative mentions up",
    "citation": "own-site citations down",
}


def topic_signals(ex, rows_b, rows_c):
    own = ex.owned
    vis = M.matched_cells(rows_b, rows_c, lambda r: own in r["men"])
    b, c = M.brand(rows_b, own, ex.owned_domains), M.brand(rows_c, own, ex.owned_domains)
    gain, gainer = None, None
    for comp in ex.brand_names:
        if comp == own:
            continue
        g = M.matched_cells(rows_b, rows_c, lambda r, comp=comp: comp in r["men"])["change"]
        if g is not None and (gain is None or g > gain):
            gain, gainer = g, comp
    moves = {
        "visibility": None if vis["change"] is None else -vis["change"],
        "negative": M.diff(b["negative_rate"], c["negative_rate"]),
        "citation": None if M.diff(b["citation_coverage"], c["citation_coverage"]) is None else -M.diff(b["citation_coverage"], c["citation_coverage"]),
    }
    driver = max(moves, key=lambda k: moves[k] if moves[k] is not None else float("-inf"))
    score = max([v for v in moves.values() if v is not None] + [0.0])
    coll_c = M.collection(rows_c, len(rows_c))
    return {
        "visibility_base": b["visibility"], "visibility_current": c["visibility"],
        "visibility_matched_change": vis["change"], "matched_cells": vis["cells"],
        "negative_rate_base": b["negative_rate"], "negative_rate_current": c["negative_rate"],
        "negative_answer_rate_base": b["negative_answer_rate"], "negative_answer_rate_current": c["negative_answer_rate"],
        "citation_coverage_base": b["citation_coverage"], "citation_coverage_current": c["citation_coverage"],
        "top_competitor_gain": gain, "top_competitor": gainer,
        "error_rate_current": coll_c["error_rate"], "answers_current": c["successful"],
        "moves": moves, "driver": driver if score > 0 else None, "score": score,
    }


def rank_topics(ex, base, cur, min_answers=200, min_cells=10):
    by_topic = defaultdict(list)
    for r in ex.answers:
        by_topic[ex.topic(r["p"])].append(r)
    out = []
    for t, rows in by_topic.items():
        s = topic_signals(ex, in_window(rows, base), in_window(rows, cur))
        s["topic"] = t
        s["low_sample"] = (s["answers_current"] or 0) < min_answers or s["matched_cells"] < min_cells
        s["collection_warning"] = (s["error_rate_current"] or 0) >= 8
        out.append(s)
    return sorted(out, key=lambda s: (s["low_sample"], -s["score"]))


# ---- deep dive -----------------------------------------------------------------
DRIVER_RATE = {
    # driver -> (numerator, denominator) per answer, for change dating and splits
    "negative": (lambda own, od: (lambda r: r["men"].get(own, (0, ""))[1] == "negative", lambda r: own in r["men"])),
    "visibility": (lambda own, od: (lambda r: own in r["men"], lambda r: True)),
    "citation": (lambda own, od: (lambda r: any(M.host(u) in od for u in r["cit"]), lambda r: True)),
}


def rate(rows, num, den):
    s = [r for r in M.ok(rows) if den(r)]
    return M.pct(sum(1 for r in s if num(r)), len(s)), len(s)


def change_date(rows, num, den, min_days=14):
    """Single split date that best separates the daily rate before and after."""
    daily = defaultdict(lambda: [0, 0])
    for r in M.ok(rows):
        if den(r):
            daily[r["d"]][1] += 1
            daily[r["d"]][0] += bool(num(r))
    days = sorted(daily)
    if len(days) < 2 * min_days:
        return None
    tot_n = sum(v[0] for v in daily.values())
    tot_d = sum(v[1] for v in daily.values())
    best, run_n, run_d = None, 0, 0
    for i, d in enumerate(days[:-1]):
        run_n += daily[d][0]
        run_d += daily[d][1]
        if i + 1 < min_days or len(days) - i - 1 < min_days:
            continue
        before, after = 100.0 * run_n / run_d, 100.0 * (tot_n - run_n) / (tot_d - run_d)
        if best is None or abs(after - before) > abs(best[2] - best[1]):
            best = (days[i + 1], before, after)
    return {"date": best[0], "before": best[1], "after": best[2]} if best else None


def split(ex, rows_b, rows_c, num, den, keyf, keyname):
    out = []
    groups = defaultdict(lambda: ([], []))
    for r in rows_b:
        groups[keyf(r)][0].append(r)
    for r in rows_c:
        groups[keyf(r)][1].append(r)
    for k, (b, c) in sorted(groups.items()):
        vb, nb = rate(b, num, den)
        vc, nc = rate(c, num, den)
        out.append({keyname: k, "base": vb, "current": vc, "change": M.diff(vb, vc), "base_n": nb, "current_n": nc})
    return out


def owned_sentence(text, brand):
    for line in (text or "").splitlines():
        if brand in line:
            return line.strip()
    return ""


def deep_dive(ex, topic, base, cur, signals, n_examples=4):
    own, od = ex.owned, ex.owned_domains
    rows = [r for r in ex.answers if ex.topic(r["p"]) == topic]
    rb, rc = in_window(rows, base), in_window(rows, cur)
    driver = signals["driver"] or "negative"
    num, den = DRIVER_RATE[driver](own, od)

    monthly = []
    for w in ex.manifest["monthly_windows"]:
        x = [r for r in rows if w["start"] <= r["d"] <= w["end"]]
        b = M.brand(x, own, od)
        monthly.append({"window": w["name"], "start": w["start"], "end": w["end"], "answers": b["successful"],
                        "visibility": b["visibility"], "negative_rate": b["negative_rate"],
                        "negative_answer_rate": b["negative_answer_rate"], "citation_coverage": b["citation_coverage"]})

    cd = change_date(rows, num, den)

    splits = {
        "engine": split(ex, rb, rc, num, den, lambda r: r["m"], "engine"),
        "country": split(ex, rb, rc, num, den, lambda r: r["c"], "country"),
        "query_type": split(ex, rb, rc, num, den, lambda r: ex.query_type(r["p"]), "query_type"),
        "prompt": split(ex, rb, rc, num, den, lambda r: r["p"], "prompt_id"),
    }
    for row in splits["prompt"]:
        row["query_type"] = ex.query_type(row["prompt_id"])
        row["prompt"] = ex.prompts[row["prompt_id"]]["prompt"]

    # Themes: what the owned brand's mentions are labelled with, by sentiment.
    def themes(x):
        c = Counter()
        for r in M.ok(x):
            if own in r["men"]:
                _, s, t = r["men"][own]
                c[(t, s)] += 1
        return c
    tb, tc = themes(rb), themes(rc)
    all_topic_themes = sorted({r["men"][b][2] for r in M.ok(rows) for b in r["men"]})
    theme_rows = []
    for t in sorted({t for t, _ in tb} | {t for t, _ in tc}):
        nb, nc = tb[(t, "negative")], tc[(t, "negative")]
        mb, mc = sum(v for (tt, _), v in tb.items() if tt == t), sum(v for (tt, _), v in tc.items() if tt == t)
        theme_rows.append({"theme": t, "negative_base": nb, "negative_current": nc,
                           "negative_rate_base": M.pct(nb, mb), "negative_rate_current": M.pct(nc, mc),
                           "multiple": (nc / nb) if nb else None})

    # Citations: biggest domain shift in this topic, and a confound check.
    cb, cc = M.citations(rb, od, ex.sources), M.citations(rc, od, ex.sources)
    domains = sorted(set(cb["domain_share"]) | set(cc["domain_share"]))
    dom_rows = [{"domain": d, "type": ex.sources.get(d, {}).get("source_type", "unclassified"),
                 "base": cb["domain_share"].get(d, 0.0), "current": cc["domain_share"].get(d, 0.0)} for d in domains]
    for d in dom_rows:
        d["change"] = d["current"] - d["base"]
    dom_rows.sort(key=lambda d: -abs(d["change"]))
    # The domain whose share moved most, other than the brand's own site (citing its own
    # site is part of the citation measure, so checking it against itself is circular).
    # Only a shift of 3 pp or more is worth checking.
    shifted = [d for d in dom_rows if d["domain"] not in od and abs(d["change"]) >= 3]
    top_dom = shifted[0]["domain"] if shifted else None
    confound = []
    if top_dom:
        cites = lambda r: any(M.host(u) == top_dom for u in r["cit"])
        for label, x in (("base", rb), ("current", rc)):
            with_d, n_with = rate([r for r in x if r["ok"] and cites(r)], num, den)
            without, n_without = rate([r for r in x if r["ok"] and not cites(r)], num, den)
            share = M.pct(sum(1 for r in M.ok(x) if cites(r)), len(M.ok(x)))
            confound.append({"window": label, "answers_citing_domain": share, "rate_with": with_d, "n_with": n_with,
                             "rate_without": without, "n_without": n_without})

    comps = []
    for b in ex.brand_names:
        mc = M.matched_cells(rb, rc, lambda r, b=b: b in r["men"])
        bb, bc = M.brand(rb, b), M.brand(rc, b)
        comps.append({"brand": b, "visibility_current": bc["visibility"], "visibility_matched_change": mc["change"],
                      "negative_rate_base": bb["negative_rate"], "negative_rate_current": bc["negative_rate"],
                      "avg_position_current": bc["avg_position"]})

    # Evidence: every current-window answer that names the owned brand, plus a few to read.
    evidence = []
    for r in M.ok(rc):
        if own in r["men"]:
            pos, sent, theme = r["men"][own]
            evidence.append({"answer_id": r["id"], "date": r["d"], "engine": r["m"], "country": r["c"],
                             "prompt_id": r["p"], "query_type": ex.query_type(r["p"]), "position": pos,
                             "sentiment": sent, "theme": theme,
                             "cites_" + (top_dom or "domain"): any(M.host(u) == top_dom for u in r["cit"]),
                             "cited_domains": " ".join(sorted({M.host(u) for u in r["cit"]})), "_r": r})
    evidence.sort(key=lambda e: (e["date"], e["answer_id"]))
    examples = pick_examples(ex, rows, cd, driver, num, den, n_examples)
    for e in evidence:
        e["owned_sentence"] = owned_sentence(ex.text(e.pop("_r")).get("response_text"), own)

    return {"topic": topic, "driver": driver, "monthly": monthly, "change_date": cd, "splits": splits,
            "themes": theme_rows, "topic_themes": all_topic_themes, "domains": dom_rows, "top_domain": top_dom,
            "confound": confound, "competitors": comps, "evidence": evidence, "examples": examples,
            "base_n": len(M.ok(rb)), "current_n": len(M.ok(rc))}


def pick_examples(ex, rows, cd, driver, num, den, n):
    """A few answers to read: after the change, the driving outcome, spread over
    engines; plus one before the change on the same question for contrast."""
    own = ex.owned
    pivot = cd["date"] if cd else None
    # "Problem" is the adverse outcome: a negative mention for the negative driver,
    # but NOT being named / NOT citing the own site for the other two drivers.
    problem = num if driver == "negative" else (lambda r: not num(r))
    after = [r for r in M.ok(rows) if (pivot is None or r["d"] >= pivot) and den(r) and problem(r)]
    after.sort(key=lambda r: (r["d"], r["id"]))
    picked, engines = [], set()
    for r in after:
        if r["m"] not in engines:
            picked.append(("after", r))
            engines.add(r["m"])
        if len(picked) >= n:
            break
    if picked and pivot:
        p0 = picked[0][1]
        before = [r for r in M.ok(rows) if r["d"] < pivot and r["p"] == p0["p"] and r["m"] == p0["m"] and den(r) and not problem(r)]
        if before:
            picked.insert(0, ("before", max(before, key=lambda r: r["d"])))
    out = []
    for when, r in picked:
        full = ex.text(r)
        out.append({"when": when, "answer_id": r["id"], "date": r["d"], "engine": r["m"], "country": r["c"],
                    "prompt_id": r["p"], "mention": r["men"].get(own), "text": full["response_text"]})
    return out


# ---- data health -----------------------------------------------------------------
def data_health(ex, base, cur):
    own = ex.owned
    rb, rc = in_window(ex.answers, base), in_window(ex.answers, cur)
    by_country = []
    for c in sorted({k[1] for k in ex.planned}):
        for label, w, rows in (("base", base, rb), ("current", cur, rc)):
            x = [r for r in rows if r["c"] == c]
            col = M.collection(x, planned_count(ex, w, lambda d, cc, m, p, c=c: cc == c))
            by_country.append({"country": c, "window": label, **col})
    # error hotspots in the current window
    cells = defaultdict(list)
    for r in rc:
        cells[(r["m"], r["c"], ex.topic(r["p"]))].append(r)
    overall = M.collection(rc, len(rc))["error_rate"] or 0
    hot = []
    for (m, c, t), x in cells.items():
        er = M.pct(sum(not r["ok"] for r in x), len(x))
        if len(x) >= 200 and er is not None and er >= max(8.0, 2 * overall):
            hot.append({"engine": m, "country": c, "topic": t, "attempts": len(x), "error_rate": er})
    hot.sort(key=lambda h: -h["error_rate"])
    # engine mix in the plan
    mix = []
    pb, pc = Counter(), Counter()
    for (d, c, m, p) in ex.planned:
        if base[1] <= d <= base[2]:
            pb[m] += 1
        if cur[1] <= d <= cur[2]:
            pc[m] += 1
    for m in sorted(set(pb) | set(pc)):
        vb = M.brand([r for r in rb if r["m"] == m], own)["visibility"]
        mix.append({"engine": m, "plan_share_base": M.pct(pb[m], sum(pb.values())), "plan_share_current": M.pct(pc[m], sum(pc.values())),
                    "owned_visibility_base": vb})
    pooled = M.diff(M.brand(rb, own)["visibility"], M.brand(rc, own)["visibility"])
    matched = M.matched_cells(rb, rc, lambda r: own in r["men"])
    return {"checks": ex.checks, "by_country": by_country, "error_hotspots": hot, "overall_error_rate": overall,
            "engine_mix": mix, "pooled_change": pooled, "matched": matched,
            "missing_total": len(ex.missing_keys), "planned_total": len(ex.planned)}


def headline(ex, base, cur):
    own = ex.owned
    rb, rc = in_window(ex.answers, base), in_window(ex.answers, cur)
    b, c = M.brand(rb, own, ex.owned_domains), M.brand(rc, own, ex.owned_domains)
    sb, sc = M.share_of_voice(rb, ex.brand_names), M.share_of_voice(rc, ex.brand_names)
    cb, cc = M.citations(rb, ex.owned_domains, ex.sources), M.citations(rc, ex.owned_domains, ex.sources)
    colb = M.collection(rb, planned_count(ex, base))
    colc = M.collection(rc, planned_count(ex, cur))
    by_qt = {}
    for qt in ("Branded", "Unbranded"):
        xb = [r for r in rb if ex.query_type(r["p"]) == qt]
        xc = [r for r in rc if ex.query_type(r["p"]) == qt]
        by_qt[qt] = {"base": M.brand(xb, own)["visibility"], "current": M.brand(xc, own)["visibility"],
                     "matched_change": M.matched_cells(xb, xc, lambda r: own in r["men"])["change"]}
    return {"base": {**b, "share_of_voice": sb[own], **{k: v for k, v in cb.items() if not isinstance(v, dict)}, **colb},
            "current": {**c, "share_of_voice": sc[own], **{k: v for k, v in cc.items() if not isinstance(v, dict)}, **colc},
            "share_of_voice_all": {"base": sb, "current": sc}, "by_query_type": by_qt}
