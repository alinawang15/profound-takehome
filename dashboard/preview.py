"""Build a standalone, offline preview of the exploratory dashboard.

    python3 dashboard/preview.py cube.json dashboard/preview.html [--d3 path/to/d3.min.js]

The dashboard page (index.html) was written for Claude's data dashboards, which
supply a small runtime (dash.data, dash.calc, dash.draw, filters) and theme
tokens. This script wraps the same page in a minimal stand-in for that runtime,
inlines the summary data and the light theme from look.json, and writes one HTML
file that opens in any browser. The page's own calculations run unchanged.
d3 v7 is loaded from cdnjs unless --d3 points to a local copy.
"""
import argparse
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))

RUNTIME = r"""
(function () {
  const sources = {}, loaders = {}, calcs = {}, draws = {}, onData = [];
  const defaults = {base: 'P1', cur: 'P2', engine: '', country: '', qt: '', topic: ''};
  let params = Object.assign({}, defaults), cache = {};
  const root = getComputedStyle(document.documentElement);
  const colors = [0, 1, 2, 3, 4, 5].map((i) => 'var(--chart-' + i + ')');
  function data(id) {
    if (sources[id]) return sources[id];
    const c = calcs[id];
    if (!c) return {status: 'missing', data: []};
    if (!cache[id]) {
      const ins = c.inputs.map((i) => data(i).data);
      try { cache[id] = {status: 'ok', data: c.fn(...ins)}; }
      catch (e) { console.error(id, e); cache[id] = {status: 'error', data: null, message: String(e)}; }
    }
    return cache[id];
  }
  function render() {
    cache = {};
    onData.forEach((f) => f());
    document.querySelectorAll('[data-draw]').forEach((el) => {
      const d = draws[el.dataset.draw];
      if (!d) return;
      if (typeof d === 'function') d(el);
      else { if (!el._made) el._made = d.mount ? d.mount(el) : null; if (d.update) d.update(el, el._made); }
    });
  }
  window.dash = {
    data, colors,
    loader: (id, o) => { loaders[id] = o; },
    calc: (id, o) => { calcs[id] = o; },
    draw: (name, fn) => { if (fn) draws[name] = fn; else render(); },
    onData: (fn) => { onData.push(fn); },
    params: () => Object.assign({}, params),
    setParams: (o) => { for (const k in o) { if (o[k] == null) delete params[k]; else params[k] = o[k]; } render(); },
    resetParams: () => { params = Object.assign({}, defaults); render(); },
    setLink: () => {}, refresh: () => {},
    _boot: (cube) => {
      const out = loaders.cube ? loaders.cube.fn({answer: cube}) : cube;
      sources.cube = {status: 'ok', data: out.data || out, columns: out.columns};
      const q = new URLSearchParams(location.search);
      for (const k of Object.keys(defaults)) if (q.get(k) != null) params[k] = q.get(k);
      render();
      let w = innerWidth; addEventListener('resize', () => { if (innerWidth !== w) { w = innerWidth; render(); } });
    }
  };
})();
"""


def tokens(look):
    t = look["light"]
    v = {
        "--color-bg": t["ground"], "--color-panel": t["card"], "--color-fg": t["text"], "--color-fg-muted": t["muted"],
        "--color-border-line": t["border"], "--color-ok": t["good"], "--color-warn": t["warning"], "--color-bad": t["bad"],
        "--cds-radius": look["corners"], "--font-anthropic-sans": look["fonts"]["text"], "--font-anthropic-serif": look["fonts"]["display"],
        "--cds-font-size-caption": look["sizes"]["caption"], "--cds-font-size-body": look["sizes"]["body"],
        "--cds-font-size-heading": look["sizes"]["heading"], "--cds-font-size-title": look["sizes"]["title"],
        "--cds-font-weight-medium": "500", "--cds-gap-xs": "4px", "--cds-gap-sm": "8px", "--cds-gap-md": "12px",
        "--cds-gap-lg": "20px", "--cds-gap-xl": "32px", "--cds-pad-md": "12px", "--cds-pad-lg": "18px",
        "--cds-chart-grid": t["border"], "--cds-chart-axis": t["border"], "--cds-chart-muted": t["border"],
        "--cds-text-secondary": t["muted"], "--cds-surface-popover": t["card"], "--cds-border": t["border"],
        "--cds-shadow-popover": "0 6px 24px rgba(0,0,0,.12)",
    }
    v.update({f"--chart-{i}": c for i, c in enumerate(t["charts"])})
    return ":root{" + ";".join(f"{k}:{val}" for k, val in v.items()) + "}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cube")
    ap.add_argument("out")
    ap.add_argument("--d3", help="local d3.min.js to inline instead of loading from cdnjs")
    a = ap.parse_args()
    page = open(os.path.join(HERE, "index.html"), encoding="utf-8").read()
    look = json.load(open(os.path.join(HERE, "look.json")))
    cube = open(a.cube, encoding="utf-8").read()
    page = re.sub(r"<meta name=\"dash-[^>]*>\n?", "", page)
    d3 = f"<script>{open(a.d3).read()}</script>" if a.d3 else '<script src="https://cdnjs.cloudflare.com/ajax/libs/d3/7.9.0/d3.min.js"></script>'
    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Meridian Motion AEO dashboard (offline preview)</title>
<style>{tokens(look)} body{{margin:0;background:var(--color-bg);color:var(--color-fg);font-family:var(--font-anthropic-sans)}}
#dash-root{{max-width:1240px;margin:0 auto;padding:28px 24px 48px}}
.dash-select{{font:inherit;font-size:13px;color:var(--color-fg);background:var(--color-panel);border:1px solid var(--color-border-line);border-radius:var(--cds-radius);padding:6px 8px}}</style>
{d3}<script>{RUNTIME}</script></head>
<body><div id="dash-root">
{page}
</div>
<script>dash._boot({cube});</script>
</body></html>"""
    open(a.out, "w", encoding="utf-8").write(html)
    print(f"Wrote {a.out} ({os.path.getsize(a.out) / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
