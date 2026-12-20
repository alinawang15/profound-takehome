"""Measures from data_dictionary.txt. Every function takes a list of answer
records (from load.Export.answers) and returns plain numbers.
A zero denominator returns None (unavailable), never 0."""
from collections import Counter, defaultdict


def pct(n, d):
    return None if not d else 100.0 * n / d


def host(url):
    return url.split("/")[2]


def ok(rows):
    return [r for r in rows if r["ok"]]


def collection(rows, planned_n):
    """Planned, observed, missing, coverage and error rate for one scope."""
    obs = len(rows)
    succ = sum(r["ok"] for r in rows)
    return {"planned": planned_n, "observed": obs, "successful": succ, "errors": obs - succ,
            "missing": planned_n - obs, "coverage": pct(obs, planned_n),
            "successful_coverage": pct(succ, planned_n), "error_rate": pct(obs - succ, obs)}


def brand(rows, name, owned_domains=None):
    """Visibility, position, sentiment and citation measures for one brand."""
    s = ok(rows)
    S = len(s)
    m = [r["men"][name] for r in s if name in r["men"]]
    M = len(m)
    first = sum(1 for x in m if x[0] == 1)
    posn = sum(1 for x in m if x[1] == "positive")
    neg = sum(1 for x in m if x[1] == "negative")
    neu = M - posn - neg
    out = {
        "successful": S, "mentions": M,
        "visibility": pct(M, S),
        "avg_position": (sum(x[0] for x in m) / M) if M else None,
        "first_position_rate": pct(first, S),
        "first_position_conditional": pct(first, M),
        "positive_rate": pct(posn, M), "neutral_rate": pct(neu, M), "negative_rate": pct(neg, M),
        "net_sentiment": None if not M else pct(posn, M) - pct(neg, M),
        # Not in the dictionary: share of ALL successful answers carrying a negative
        # mention of the brand. Combines how often it is named with how it is framed.
        "negative_answer_rate": pct(neg, S),
    }
    if owned_domains is not None:
        out["citation_coverage"] = pct(sum(1 for r in s if any(host(u) in owned_domains for u in r["cit"])), S)
    return out


def share_of_voice(rows, brand_names):
    s = ok(rows)
    counts = Counter(b for r in s for b in r["men"])
    total = sum(counts[b] for b in brand_names)
    return {b: pct(counts[b], total) for b in brand_names}


def citations(rows, owned_domains, sources):
    """Reference counts (repeats included), unique occurrences, coverage and shares."""
    s = ok(rows)
    refs = [host(u) for r in s for u in r["cit"]]
    R = len(refs)
    by_dom = Counter(refs)
    by_type = Counter(sources.get(h, {}).get("source_type", "unclassified") for h in refs)
    per_engine = defaultdict(lambda: [0, 0])
    for r in s:
        for u in r["cit"]:
            per_engine[r["m"]][1] += 1
            per_engine[r["m"]][0] += host(u) in owned_domains
    eb = [100.0 * a / b for a, b in per_engine.values() if b]
    return {
        "references": R,
        "unique_occurrences": sum(len(set(r["cit"])) for r in s),
        "distinct_urls": len({u for r in s for u in r["cit"]}),
        "any_citation_coverage": pct(sum(1 for r in s if r["cit"]), len(s)),
        "owned_citation_coverage": pct(sum(1 for r in s if any(host(u) in owned_domains for u in r["cit"])), len(s)),
        "owned_reference_share": pct(sum(by_dom[d] for d in owned_domains), R),
        "engine_balanced_owned_reference_share": (sum(eb) / len(eb)) if eb else None,
        "engines_contributing": len(eb),
        "domain_share": {d: pct(n, R) for d, n in by_dom.most_common()},
        "type_share": {t: pct(n, R) for t, n in by_type.most_common()},
    }


def matched_cells(base_rows, cur_rows, value, key=lambda r: (r["p"], r["m"], r["c"])):
    """Mean of a per-answer 0/1 value over cells with a successful answer in both
    windows, each cell weighted equally (the dictionary's matched cell measure).
    value(r) -> 0/1 for a successful answer."""
    def cells(rows):
        c = defaultdict(lambda: [0, 0])
        for r in ok(rows):
            c[key(r)][0] += value(r)
            c[key(r)][1] += 1
        return c
    b, c = cells(base_rows), cells(cur_rows)
    both = [k for k in b if k in c]
    if not both:
        return {"base": None, "current": None, "change": None, "cells": 0, "excluded": len(set(b) | set(c))}
    vb = 100.0 * sum(b[k][0] / b[k][1] for k in both) / len(both)
    vc = 100.0 * sum(c[k][0] / c[k][1] for k in both) / len(both)
    return {"base": vb, "current": vc, "change": vc - vb, "cells": len(both), "excluded": len(set(b) | set(c)) - len(both)}


def diff(a, b):
    return None if a is None or b is None else b - a
