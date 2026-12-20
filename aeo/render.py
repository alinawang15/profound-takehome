"""Turn the analysis into one self-contained HTML brief for the director."""
import html
from collections import Counter
from datetime import datetime, timezone

E = lambda s: html.escape(str(s), quote=True)


def p(v, d=1):
    return "–" if v is None else f"{v:.{d}f}%"


def pp(v, d=1):
    if v is None:
        return "–"
    return ("+" if v > 0 else "−" if v < 0 else "±") + f"{abs(v):.{d}f} pp"


def num(v):
    return "–" if v is None else f"{v:,}"


def tone(v, good_up=True, flat=1.0):
    if v is None or abs(v) < flat:
        return "flat"
    return "good" if (v > 0) == good_up else "bad"


DRIVER_LABEL = {
    "negative": ("negative share of {own} mentions", False),
    "visibility": ("share of answers naming {own}", True),
    "citation": ("share of answers citing {own}'s site", True),
}


def table(head, rows, cls=""):
    h = "".join(f"<th>{E(x)}</th>" for x in head)
    b = "".join("<tr>" + "".join(c if c.startswith("<td") else f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="tw"><table class="{cls}"><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>'


def td(text, cls=""):
    return f'<td class="{cls}">{text}</td>'


def line_chart(monthly, series, height=230):
    W, H, ml, mr, mt, mb = 640, height, 44, 120, 14, 30
    xs = [ml + i * (W - ml - mr) / (len(monthly) - 1) for i in range(len(monthly))]
    vals = [m[k] for m in monthly for k, _, _ in series if m[k] is not None]
    top = max(10, max(vals) * 1.15) if vals else 10
    top = (int(top / 10) + 1) * 10
    y = lambda v: mt + (H - mt - mb) * (1 - v / top)
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Monthly trend" class="chart">']
    for t in range(0, top + 1, 10 if top <= 60 else 20):
        out.append(f'<line x1="{ml}" x2="{W - mr}" y1="{y(t):.1f}" y2="{y(t):.1f}" class="grid"/>'
                   f'<text x="{ml - 6}" y="{y(t) + 4:.1f}" text-anchor="end" class="ax">{t}%</text>')
    for i, m in enumerate(monthly):
        out.append(f'<text x="{xs[i]:.1f}" y="{H - 8}" text-anchor="middle" class="ax">{E(m["window"])}</text>')
    for k, label, color in series:
        pts = [(xs[i], y(m[k])) for i, m in enumerate(monthly) if m[k] is not None]
        out.append('<polyline fill="none" style="stroke:%s" stroke-width="2.25" points="%s"/>' % (color, " ".join(f"{a:.1f},{b:.1f}" for a, b in pts)))
        for (a, b), m in zip(pts, [m for m in monthly if m[k] is not None]):
            out.append(f'<circle cx="{a:.1f}" cy="{b:.1f}" r="3.5" style="fill:{color}"><title>{E(m["window"])}: {m[k]:.1f}%</title></circle>'
                       f'<text x="{a:.1f}" y="{b - 8:.1f}" text-anchor="middle" class="lbl">{m[k]:.0f}</text>')
        if pts:
            out.append(f'<text x="{pts[-1][0] + 10:.1f}" y="{pts[-1][1] + 4:.1f}" class="key" style="fill:{color}">{E(label)}</text>')
    out.append("</svg>")
    return "".join(out)


def consistency(rows, flat=3.0):
    rows = [r for r in rows if r["change"] is not None]
    up = sum(1 for r in rows if r["change"] >= flat)
    down = sum(1 for r in rows if r["change"] <= -flat)
    return up, down, len(rows)


def brief(ex, base, cur, head, ranked, dive, health, chosen_by, appendix=False):
    own = ex.owned
    dl, good_up = DRIVER_LABEL[dive["driver"]]
    dl = dl.format(own=own)
    t = dive["topic"]
    sig = next(s for s in ranked if s["topic"] == t)
    cd = dive["change_date"]
    mon = dive["monthly"]
    key = {"negative": "negative_rate", "visibility": "visibility", "citation": "citation_coverage"}[dive["driver"]]
    vb = {"negative": sig["negative_rate_base"], "visibility": sig["visibility_base"], "citation": sig["citation_coverage_base"]}[dive["driver"]]
    vc = {"negative": sig["negative_rate_current"], "visibility": sig["visibility_current"], "citation": sig["citation_coverage_current"]}[dive["driver"]]

    # --- consistency facts, all generated
    eu, ed, en = consistency(dive["splits"]["engine"])
    cu, cdn, cn = consistency(dive["splits"]["country"])
    pu, pdn, pn = consistency(dive["splits"]["prompt"])
    same = (lambda u, d: u if not good_up else d)
    worse = lambda u, d: (u if not good_up else d)

    lead = (f"In <b>{E(t)}</b> answers, the {E(dl)} went from <b>{p(vb)}</b> to <b>{p(vc)}</b> "
            f"({pp(None if vb is None or vc is None else vc - vb)})")
    if cd:
        lead += f", starting on <b>{E(cd['date'])}</b>"
    lead += "."
    if sig["score"] < 3:
        lead = ("<b>No topic moved by 3 pp or more between these windows, so there is no strong candidate this week.</b> "
                "The largest move is shown below; treat it as a watch item, not a finding. ") + lead
    reach = ""
    if dive["driver"] == "negative":
        reach = (f" Because {E(own)} is also named more often here ({p(sig['visibility_base'])} → {p(sig['visibility_current'])} of answers), "
                 f"<b>{p(sig['negative_answer_rate_current'])}</b> of all {E(t)} answers now describe {E(own)} negatively, up from {p(sig['negative_answer_rate_base'])}.")

    why = []
    why.append(f"Broad: {worse(eu, ed)} of {en} engines, {worse(cu, cdn)} of {cn} countries, {worse(pu, pdn)} of {pn} questions tracked in both windows.")
    if dive["driver"] == "negative":
        others = [c for c in dive["competitors"] if c["brand"] != own and c["negative_rate_current"] is not None and c["negative_rate_base"] is not None]
        if others:
            lo = min(c["negative_rate_current"] for c in others)
            hi = max(c["negative_rate_current"] for c in others)
            mx = max((c["negative_rate_current"] - c["negative_rate_base"] for c in others), key=abs)
            if abs(mx) < 3:
                why.append(f"Specific to {E(own)}: the other {len(others)} brands stay at {p(lo)} to {p(hi)} negative in the same answers.")
    if cd:
        mid = (cd["before"] + cd["after"]) / 2
        later = [mm[key] for mm in mon if mm["start"] >= cd["date"] and mm[key] is not None]
        up_ = cd["after"] > cd["before"]
        holds = bool(later) and all((v > mid) if up_ else (v < mid) for v in later)
        why.append(f"Sudden: it starts on {E(cd['date'])}" + (" and holds in every month since." if holds else ", though later months do not all stay at the new level."))
    rank_pos = [s["topic"] for s in ranked].index(t) + 1
    why.append(f"Ranks #{rank_pos} of {len(ranked)} topics by size of move ({sig['score']:.1f} pp)" + (
        f"; pinned by the team (--topic). #1 by score is {E(ranked[0]['topic'])}." if chosen_by == "pinned" and rank_pos > 1 else "."))
    if (sig["top_competitor_gain"] or 0) >= 5:
        why.append(f"A competitor gained: {E(sig['top_competitor'])} is up {pp(sig['top_competitor_gain'])} like for like in the same answers.")
    if (sig["error_rate_current"] or 0) < 8:
        why.append(f"Not a collection problem: {p(sig['error_rate_current'])} errors in this topic.")
    else:
        why.append(f"Caution: the error rate for this topic is {p(sig['error_rate_current'])} in the current window.")

    conf = dive["confound"]
    td_ = dive["top_domain"]
    cannot = ["Why it happened: the data records what engines said, not what changed on any site or product.",
              "Whether it affects traffic or sales: the export has no such data."]
    if dive["driver"] == "negative":
        mults = [r["multiple"] for r in dive["themes"] if r["multiple"]]
        if mults and max(mults) / min(mults) <= 1.5:
            cannot.insert(1, f"Whether there is a real product problem: the rise is spread across all {len(mults)} theme labels in this topic, so none stands out.")
        elif mults:
            top_theme = max((r for r in dive["themes"] if r["multiple"]), key=lambda r: r["multiple"])
            cannot.insert(1, f"Whether there is a real product problem: the rise is largest for “{E(top_theme['theme'])}” ({top_theme['multiple']:.1f}×), but themes are labels on the sentence, not verified product facts.")
    if conf and td_:
        c_cur = next((c for c in conf if c["window"] == "current"), None)
        if c_cur and c_cur["rate_with"] is not None and c_cur["rate_without"] is not None:
            gap = c_cur["rate_with"] - c_cur["rate_without"]
            dom_row = next(d for d in dive["domains"] if d["domain"] == td_)
            if abs(gap) < 3:
                cannot.insert(1, f"Whether {E(td_)} caused it: its share of citations here moved {pp(dom_row['change'])}, but answers citing it are no different ({p(c_cur['rate_with'])} vs {p(c_cur['rate_without'])}).")
            else:
                cannot.insert(1, f"Whether {E(td_)} caused it. Answers citing it differ ({p(c_cur['rate_with'])} vs {p(c_cur['rate_without'])} without), which is a lead to check, not proof.")

    todo = []
    if dive["driver"] == "negative":
        todo.append(f"List the exact claims engines make about {E(own)} here (evidence.csv has every answer).")
        if td_:
            todo.append(f"Read the {E(td_)} pages these answers cite.")
        todo.append(f"Ask {E(own)} what changed around {E(cd['date']) if cd else 'that date'}: its own {E(t.lower())} pages, product details, returns or reviews.")
        todo.append("Respond with content only once the claims are checked against real product facts.")
    elif dive["driver"] == "citation":
        todo.append(f"Check that {E(own)}'s {E(t.lower())} pages that used to be cited are live, indexable and unchanged since {E(cd['date']) if cd else 'the change'}.")
        todo.append("Compare which sources engines cite instead (the citation table, with --appendix).")
        todo.append(f"Ask {E(own)} about site changes, redirects or removed pages around that date.")
    else:
        todo.append(f"Read answers where competitors are named and {E(own)} is not, and list what they are recommended for.")
        todo.append("Compare cited sources before and after the change.")
        todo.append(f"Ask {E(own)} about launches, pricing or content changes around that date.")

    # --- sections
    tiles = [
        ("Negative share of mentions", p(sig["negative_rate_current"]), f"was {p(sig['negative_rate_base'])}", tone(M_(sig, 'negative_rate'), False)),
        ("Answers with a negative mention", p(sig["negative_answer_rate_current"]), f"was {p(sig['negative_answer_rate_base'])}", tone(M_(sig, 'negative_answer_rate'), False)),
        ("Visibility (like for like)", pp(sig["visibility_matched_change"]), f"now {p(sig['visibility_current'])} of answers", tone(sig["visibility_matched_change"], True)),
        ("Answers analysed", num(dive["current_n"]), f"baseline {num(dive['base_n'])}", "flat"),
    ]
    tiles_html = "".join(f'<div class="tile"><div class="tl">{E(a)}</div><div class="tv {c}">{b}</div><div class="ts">{E(s)}</div></div>' for a, b, s, c in tiles)

    short = {"negative": "negative share", "citation": "own site cited", "visibility": "visibility"}[dive["driver"]]
    chart = line_chart(mon, [(key, short, "var(--c2)"),
                             ("visibility", "visibility", "var(--c1)")] if key != "visibility" else
                       [("visibility", "visibility", "var(--c1)")])

    def split_table(rows, label):
        body = []
        for r in rows:
            body.append([E(r[label] if label != "country" else {"CA": "Canada"}.get(r[label], r[label])),
                         p(r["base"]), p(r["current"]), td(pp(r["change"]), tone(r["change"], good_up, 3)), num(r["current_n"])])
        return table([label.replace("_", " ").capitalize(), "Baseline", "Current", "Change", "Mentions now" if dive["driver"] == "negative" else "Answers now"], body)

    prompt_rows = [[E(r["prompt_id"]), E(r["query_type"]), p(r["base"]), p(r["current"]), td(pp(r["change"]), tone(r["change"], good_up, 3)), num(r["current_n"]),
                    td(E(r["prompt"]), "txt")] for r in dive["splits"]["prompt"]]

    theme_rows = [[E(r["theme"]), num(r["negative_base"]), num(r["negative_current"]), p(r["negative_rate_base"]), p(r["negative_rate_current"]),
                   "–" if r["multiple"] is None else f"{r['multiple']:.1f}×"] for r in dive["themes"]]

    dom_rows = [[E(d["domain"]), E(d["type"]), p(d["base"]), p(d["current"]), td(pp(d["change"]), "flat")] for d in dive["domains"][:8]]
    conf_rows = [[E(c["window"].capitalize()), p(c["answers_citing_domain"]), f"{p(c['rate_with'])} <span class=m>(n={num(c['n_with'])})</span>",
                  f"{p(c['rate_without'])} <span class=m>(n={num(c['n_without'])})</span>"] for c in conf]

    comp_rows = [[("<b>%s</b>" % E(c["brand"])) if c["brand"] == own else E(c["brand"]), p(c["visibility_current"]),
                  td(pp(c["visibility_matched_change"]), tone(c["visibility_matched_change"], True) if c["brand"] == own else "flat"),
                  p(c["negative_rate_base"]), p(c["negative_rate_current"]),
                  "–" if c["avg_position_current"] is None else f"{c['avg_position_current']:.2f}"] for c in dive["competitors"]]

    ex_html = []
    for e in dive["examples"]:
        lines = []
        for ln in (e["text"] or "").splitlines():
            cls = ' class="hl"' if own in ln else ""
            lines.append(f"<div{cls}>{E(ln)}</div>")
        men = e["mention"]
        tag = f"{own}: position {men[0]}, {men[1]}, theme “{men[2]}”" if men else f"{own} not named"
        ex_html.append(f'<div class="ex"><div class="exh"><b>{"Before" if e["when"] == "before" else "After"}</b> · {E(e["answer_id"])} · {E(e["date"])} · {E(e["engine"])} · {E(e["country"])} · {E(e["prompt_id"])}'
                       f'<br><span class="m">{E(tag)}</span></div><div class="ext">{"".join(lines)}</div></div>')

    def why_text(s):
        parts = []
        mv = s["moves"]
        if mv["visibility"] is not None and mv["visibility"] >= 3:
            parts.append(f"visibility {pp(-mv['visibility'])} like for like")
        if mv["negative"] is not None and mv["negative"] >= 3:
            parts.append(f"negative mentions {pp(mv['negative'])}")
        if mv["citation"] is not None and mv["citation"] >= 3:
            parts.append(f"own-site citations {pp(-mv['citation'])}")
        if (s["top_competitor_gain"] or 0) >= 5:
            parts.append(f"{s['top_competitor']} {pp(s['top_competitor_gain'])}")
        if s["collection_warning"]:
            parts.append("high error rate")
        if s["low_sample"]:
            parts.append("small sample")
        return "; ".join(parts) or "no large move"

    rank_rows = []
    for i, s in enumerate(ranked, 1):
        name = f"<b>{E(s['topic'])}</b> ← this brief" if s["topic"] == t else E(s["topic"])
        rank_rows.append([f"{i}. {name}", td(E(why_text(s)), "txt"), f"{s['score']:.1f}", p(s["visibility_current"]), td(pp(s["visibility_matched_change"]), tone(s["visibility_matched_change"], True)),
                          td(pp(M_(s, "negative_rate")), tone(M_(s, "negative_rate"), False)), td(pp(M_(s, "citation_coverage")), tone(M_(s, "citation_coverage"), True)),
                          p(s["error_rate_current"])])

    hb, hc = head["base"], head["current"]
    hrow = lambda label, k, f=p, good=True: [label, f(hb.get(k)), f(hc.get(k)), td(pp(None if hb.get(k) is None or hc.get(k) is None else hc[k] - hb[k]) if f is p else "", tone(None if hb.get(k) is None or hc.get(k) is None else hc[k] - hb[k], good) if f is p else "")]
    pos_f = lambda v: "–" if v is None else f"{v:.2f}"
    m = health["matched"]
    head_rows = [
        hrow("Visibility (pooled)", "visibility"),
        ["Visibility (like for like)", p(m["base"]), p(m["current"]), td(pp(m["change"]), tone(m["change"], True))],
        hrow("Share of voice", "share_of_voice"),
        ["Average position", pos_f(hb["avg_position"]), pos_f(hc["avg_position"]), ""],
        hrow("First position rate", "first_position_rate"),
        hrow("Negative share of mentions", "negative_rate", good=False),
        ["Net sentiment", pp(hb["net_sentiment"]), pp(hc["net_sentiment"]), ""],
        hrow("Answers citing own site", "owned_citation_coverage"),
        hrow("Owned share of citation references", "owned_reference_share"),
        hrow("Collection coverage", "coverage"),
        hrow("Error rate", "error_rate", good=False),
        ["Successful answers", num(hb["successful"]), num(hc["successful"]), ""],
    ]
    qt_rows = [[E(k), p(v["base"]), p(v["current"]), td(pp(v["matched_change"]), tone(v["matched_change"], True))] for k, v in head["by_query_type"].items()]

    chk_rows = [[E(c["check"]), td(E(c["status"]), {"pass": "good", "warn": "warnc", "fail": "bad"}[c["status"]]), td(E(c["detail"]), "txt")] for c in health["checks"]]
    ctry_rows = [[E({"CA": "Canada"}.get(r["country"], r["country"])), E(r["window"]), num(r["planned"]), num(r["observed"]), num(r["missing"]),
                  p(r["coverage"]), p(r["error_rate"])] for r in health["by_country"]]
    hot_rows = [[E(h["engine"]), E(h["country"]), E(h["topic"]), num(h["attempts"]), td(p(h["error_rate"]), "bad")] for h in health["error_hotspots"][:12]]
    mix_rows = [[E(x["engine"]), p(x["plan_share_base"]), p(x["plan_share_current"]), td(pp(M.diff(x["plan_share_base"], x["plan_share_current"])), "flat"), p(x["owned_visibility_base"])]
                for x in health["engine_mix"]]

    gen = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    # --- concise sections
    pair = [e for e in dive["examples"] if e["when"] == "before"][:1] + [e for e in dive["examples"] if e["when"] == "after"][:1]
    def ex_card(e):
        men = e["mention"]
        line = next((ln for ln in (e["text"] or "").splitlines() if own in ln), f"{own} not named")
        tag = f"{men[1]}, “{men[2]}”" if men else "not named"
        return (f'<div class="ex"><div class="exh"><b>{"Before" if e["when"] == "before" else "After"}</b> · {E(e["date"])} · {E(e["engine"])} · '
                f'<span class="m">{E(e["answer_id"])} · {E(tag)}</span></div><div class="ext"><div class="hl">{E(line)}</div></div></div>')
    others = [s_ for s_ in ranked if s_["topic"] != t and s_["score"] >= 3][:3]
    watch = "".join(f"<li><b>{E(s_['topic'])}</b>: {E(why_text(s_))}.</li>" for s_ in others) or "<li>No other topic moved by 3 pp or more.</li>"
    n_pass = sum(1 for c in health["checks"] if c["status"] == "pass")
    cov = {(r["country"], r["window"]): r for r in health["by_country"] if r["window"] == "current"}
    cov_txt = ", ".join(f"{E({'CA': 'Canada'}.get(c, c))} {p(r['coverage'])}" for (c, _), r in sorted(cov.items()))
    hot = health["error_hotspots"]
    hot_txt = ""
    if hot:
        top_t = Counter((h["topic"], h["country"]) for h in hot).most_common(1)[0][0]
        rates = [h["error_rate"] for h in hot if (h["topic"], h["country"]) == top_t]
        hot_txt = (f" Watch {E(top_t[0])} in {E({'CA': 'Canada'}.get(top_t[1], top_t[1]))}: {min(rates):.0f} to {max(rates):.0f}% of collections failed on "
                   f"{len(rates)} engines, so read that slice with care.")
    health_txt = (f"{n_pass} of {len(health['checks'])} data checks pass. Collection coverage: {cov_txt}.{hot_txt} "
                  f"Overall visibility looks {pp(health['pooled_change'])} pooled but {pp(m['change'])} like for like, because engines were collected in different proportions in each window; "
                  f"the brief uses like-for-like figures.")
    concise = CONCISE.format(topic=E(t), chart=chart,
                             cd=(f"The change starts on <b>{E(cd['date'])}</b>: {p(cd['before'])} before, {p(cd['after'])} after." if cd else ""),
                             examples="".join(ex_card(e) for e in pair), watch=watch, health=health_txt)
    kw = dict(
        own=E(own), base=E(base[0]), cur=E(cur[0]), gen=E(gen), topic=E(t), lead=lead + reach,
        tiles=tiles_html, why="".join(f"<li>{w}</li>" for w in why), todo="".join(f"<li>{w}</li>" for w in todo),
        cannot="".join(f"<li>{c}</li>" for c in cannot), chart=chart,
        cd=(f"Largest single change in the daily series: <b>{E(cd['date'])}</b>, {p(cd['before'])} before vs {p(cd['after'])} after." if cd else ""),
        eng=split_table(dive["splits"]["engine"], "engine"), ctry=split_table(dive["splits"]["country"], "country"),
        qt=split_table(dive["splits"]["query_type"], "query_type"),
        prompts=table(["Question", "Type", "Baseline", "Current", "Change", "Now (n)", "Text"], prompt_rows),
        themes=table(["Theme", "Negative, baseline", "Negative, current", "Negative share, baseline", "Negative share, current", "Multiple"], theme_rows),
        topic_themes=", ".join(E(x) for x in dive["topic_themes"]),
        domains=table(["Domain", "Type", "Baseline share", "Current share", "Change"], dom_rows),
        topdom=E(td_ or "–"),
        conf=table(["Window", "Answers citing it", "Rate when cited", "Rate when not cited"], conf_rows),
        comps=table(["Brand", "Visibility now", "Like-for-like change", "Negative, baseline", "Negative, current", "Avg position"], comp_rows),
        examples="".join(ex_html), n_evidence=num(len(dive["evidence"])),
        ranking=table(["Topic", "Adverse moves", "Score", "Visibility now", "Visibility, like for like", "Negative share", "Own-site cited", "Error rate"], rank_rows),
        head=table(["Metric", "Baseline", "Current", "Change"], head_rows), qtt=table(["Query type", "Baseline", "Current", "Like for like"], qt_rows),
        pooled=pp(health["pooled_change"]), matched=pp(m["change"]), cells=num(m["cells"]),
        checks=table(["Check", "Status", "Detail"], chk_rows), ctry_t=table(["Country", "Window", "Planned", "Observed", "Missing", "Coverage", "Error rate"], ctry_rows),
        hot=table(["Engine", "Country", "Topic", "Attempts", "Error rate"], hot_rows) if hot_rows else "<p>No engine, country and topic cell has an unusual error rate.</p>",
        overall_err=p(health["overall_error_rate"]),
        mix=table(["Engine", "Plan share, baseline", "Plan share, current", "Change", f"{own} visibility, baseline"], mix_rows),
        dl=E(dl),
    )
    return TEMPLATE.format(concise=concise, appendix=APPENDIX.format(**kw) if appendix else "", **kw)


def M_(s, k):
    a, b = s.get(k + "_base"), s.get(k + "_current")
    return None if a is None or b is None else b - a


TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI answer review: {own}</title>
<meta name="claude:search" content="A weekly brief on how AI search engines describe an activewear brand. It recommends one topic to investigate, shows the evidence with tables, a monthly trend chart and example answers, ranks other topics, and reports data-quality checks. Similar to an analyst memo or answer engine optimization report.">
<style>
:root {{ color-scheme: light dark;
  --bg: light-dark(#f7f7f8, #000000); --card: light-dark(#ffffff, #131313); --fg: light-dark(#0a0a0b, #edf2f5);
  --muted: light-dark(#5e6266, #9f9f9f); --line: light-dark(#e4e4e7, #232323);
  --good: light-dark(#0b8a62, #08ffb6); --bad: light-dark(#c81e4f, #ff4d7a); --warn: light-dark(#b0650a, #f5a03c);
  --c1: light-dark(#e07a1f, #f5a03c); --c2: light-dark(#8e2bd6, #bb3eff); --hl: light-dark(#fdf1e4, #2a1d0d); }}
:root[data-theme=light] {{ color-scheme: light; }} :root[data-theme=dark] {{ color-scheme: dark; }}
* {{ box-sizing: border-box; min-width: 0; }}
body {{ margin:0; font: 14px/1.55 Inter, "SF Pro Display", -apple-system, system-ui, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; color:var(--fg); background:var(--bg); -webkit-font-smoothing: antialiased; }}
.wrap {{ max-width: 1080px; margin: 0 auto; padding: 32px 20px 56px; }}
h1 {{ font-weight: 500; font-size: 28px; line-height: 1.15; letter-spacing: -0.02em; margin: 0 0 6px; }}
h2 {{ font-weight: 500; font-size: 16px; letter-spacing: -0.01em; margin: 32px 0 12px; }}
h3 {{ font-weight: 500; font-size: 13px; color: var(--muted); margin: 0 0 8px; }}
.sub, .m, .note {{ color: var(--muted); }}
.sub {{ font-size: 12px; }} .note {{ font-size: 12px; }}
.pick {{ background: var(--card); border:1px solid var(--line); border-radius: 8px; padding: 20px 22px; margin: 22px 0; }}
.pick .eyebrow {{ display: inline-block; font-size: 12px; font-weight: 500; color: var(--c1); margin-bottom: 4px; }}
.pick h2 {{ margin: 0 0 8px; font-size: 22px; letter-spacing: -0.02em; }}
.pick > p {{ margin: 0; max-width: 80ch; }}
.tiles {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(180px,1fr)); border:1px solid var(--line); border-radius: 8px; margin: 18px 0; overflow: hidden; }}
.tile {{ padding: 14px 16px; border-right: 1px solid var(--line); margin-right: -1px; border-bottom: 1px solid var(--line); margin-bottom: -1px; }}
.tl {{ font-size: 12px; color: var(--muted); margin-bottom: 6px; }}
.tv {{ font-weight: 500; font-size: 26px; line-height: 1.1; letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }}
.ts {{ font-size: 12px; color: var(--muted); margin-top: 6px; }}
.cols {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(260px,1fr)); gap: 22px; }}
.cols ul {{ margin: 0; padding-left: 16px; }} .cols li {{ margin-bottom: 6px; font-size: 13px; }}
ul {{ padding-left: 18px; }} li {{ margin-bottom: 4px; }}
.good {{ color: var(--good); }} .bad {{ color: var(--bad); }} .flat {{ color: var(--muted); }} .warnc {{ color: var(--warn); }}
.tw {{ overflow-x:auto; }}
table {{ border-collapse: collapse; width: 100%; font-size: 12px; font-variant-numeric: tabular-nums; margin: 6px 0 4px; }}
th, td {{ padding: 9px 10px; border-bottom: 1px solid var(--line); text-align: right; white-space: nowrap; vertical-align: top; }}
th:first-child, td:first-child {{ text-align: left; padding-left: 0; }}
th {{ color: var(--muted); font-weight: 500; }}
td.txt {{ white-space: normal; text-align: left; min-width: 220px; max-width: 420px; }}
.chart {{ width: 100%; max-width: 780px; height: auto; display: block; }}
.chart .grid {{ stroke: var(--line); }} .chart .ax {{ fill: var(--muted); font-size: 11px; }} .chart .lbl {{ fill: var(--fg); font-size: 11px; }} .chart .key {{ font-size: 12px; font-weight: 500; }}
.chartcard, .ex {{ background: var(--card); border:1px solid var(--line); border-radius: 8px; }}
.ex {{ overflow: hidden; }}
.exh {{ padding: 10px 14px; font-size: 12px; border-bottom: 1px solid var(--line); }}
.ext {{ padding: 10px 14px; font-size: 13px; }} .ext div {{ margin: 2px 0; }}
.pair {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(300px,1fr)); gap: 12px; margin-top: 12px; }}
.ext .hl {{ background: var(--hl); border-radius: 4px; padding: 2px 6px; }}
code {{ font-size: 12px; }}
details {{ margin: 8px 0; }} summary {{ cursor: pointer; font-weight: 500; font-size: 13px; }}
@media print {{ .wrap {{ padding: 0; }} details {{ display:block; }} }}
</style></head><body><div class="wrap">

<h1>AI answer review: {own}</h1>
<div class="sub">Baseline: {base} · Current: {cur} · Generated {gen}. All companies and observations in this export are synthetic.</div>

<div class="pick" id="pick">
  <div class="eyebrow">Investigate this week</div>
  <h2>{topic}</h2>
  <p>{lead}</p>
  <div class="tiles">{tiles}</div>
  <div class="cols">
    <div><h3>Why this topic</h3><ul>{why}</ul></div>
    <div><h3>What the team should do</h3><ul>{todo}</ul></div>
    <div><h3>What this data cannot tell us</h3><ul>{cannot}</ul></div>
  </div>
</div>

{concise}
{appendix}
</div></body></html>
"""

from . import metrics as M  # noqa: E402  (used by the mix table)

CONCISE = """<h2 id="evidence">The evidence in one view</h2>
<div class="chartcard" style="padding:16px 16px 8px">{chart}</div>
<p class="note">Meridian Motion in {topic} answers, by monthly window (about 30 days each, from the export manifest).</p>
<div class="pair">{examples}</div>

<h2 id="watchlist">Also worth watching</h2>
<ul>{watch}</ul>

<h2 id="health">Can we trust the numbers?</h2>
<p>{health}</p>
<p class="note">Every figure is in metrics.json; every answer behind the pick is in evidence.csv; all topics are in ranking.csv. Run with <code>--appendix</code> to add the detailed tables to this page.</p>
"""

APPENDIX = """<h2 id="details">Details</h2>
<h2 id="evidence">Evidence for {topic}</h2>
<h3>Month by month</h3>
{chart}
<p class="note">{cd} Monthly windows come from the export manifest (about 30 days each, starting April 29); calendar months would leave April and October partial.</p>

<h3>Is it everywhere, or one slice?</h3>
<p class="note">The {dl}, baseline vs current. Changes of 3 pp or more are coloured.</p>
<div class="cols"><div>{eng}</div><div>{ctry}{qt}</div></div>
<details><summary>By tracked question</summary>{prompts}</details>

<h3>Themes</h3>
<p class="note">Each brand mention carries one theme label from the export. In this topic the only themes are: {topic_themes}. Themes describe the sentence; they are not verified product facts.</p>
{themes}

<h3>Citations</h3>
<p class="note">Share of citation references in this topic (repeated URLs count each time), largest shifts first.</p>
{domains}
<p class="note">Does citing <b>{topdom}</b>, the biggest shift, go with the change? The {dl} for answers that cite it vs answers that do not:</p>
{conf}

<h3>Brands in this topic</h3>
{comps}

<h3>Answers to read</h3>
<p class="note">One answer from before the change and examples after it, on different engines. The highlighted line is the one naming {own}. The full list of {n_evidence} current-window answers naming {own} in this topic, with the sentence, sentiment, theme and cited domains, is in <code>evidence.csv</code>.</p>
{examples}

<h2 id="watchlist">Other topics on the watchlist</h2>
<p class="note">Each topic is scored on the largest adverse move for {own}, in percentage points: visibility lost like for like, a rise in the negative share of mentions, or a drop in answers citing its own site. The score ranks; it does not weigh business value.</p>
{ranking}

<h2 id="overall">Overall position</h2>
{head}
<p class="note">Pooled visibility changed {pooled}, but on the same question, engine and country in both windows ({cells} cells) it changed {matched}. Use the like-for-like figure: the collection plan scheduled engines in different proportions in each window (see Data health).</p>
<h3>Branded and unbranded questions</h3>
{qtt}

<h2 id="health">Data health</h2>
{checks}
<h3>Coverage by country</h3>
{ctry_t}
<h3>Error hotspots, current window</h3>
<p class="note">Engine, country and topic cells with at least 200 attempts and an error rate of at least 8% or twice the overall rate ({overall_err}). Errors are failed collections, not absence of the brand.</p>
{hot}
<details><summary>Engine mix in the collection plan</summary>
<p class="note">Engines that name {own} more often (higher baseline visibility) carry less weight in a pooled rate when their share of the plan falls.</p>
{mix}</details>

<h2 id="method">Method</h2>
<ul class="note">
<li>Answers are deduplicated by answer ID, dated in America/New_York, and joined to the collection plan. Visibility counts a brand once per answer, over successful answers only.</li>
<li>Like-for-like change is the data dictionary's matched cell visibility: the mean over question × engine × country cells with a successful answer in both windows, each cell weighted equally.</li>
<li>“Answers with a negative mention” is not in the data dictionary: negative mentions of {own} ÷ all successful answers. It shows how many answers carry the problem, combining how often {own} is named with how it is framed.</li>
<li>The change date is estimated: the single split of the daily series that maximises the before/after difference, with at least 14 days on each side.</li>
<li>Percentage-point changes are current minus baseline. A dash means a zero denominator: unavailable, not zero.</li>
</ul>
"""
