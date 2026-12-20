# Exploratory dashboard

An interactive dashboard I used to explore the data before choosing the issue.
The weekly brief (`run_brief.py`) is the deliverable for the director; this
dashboard is how the issue was found, and it is shown in the walkthrough.

It covers every measure in the data dictionary for Meridian Motion and the six
competitors, with filters for the baseline and current windows (periods or any
month), engine, country, branded vs unbranded, and topic:

- a ranked list of topics by the largest move against Meridian Motion; selecting a topic focuses the page on it;
- that topic month by month (visibility, negative share, own-site citations), with headline cards;
- a brand comparison table, visibility by month for all brands, citation sources by type and domain, and collection health by engine and country.

Every visibility change is shown both pooled and like for like (the data
dictionary's matched cell measure), because the collection plan's engine mix
changes between windows.

## Files

| File | What it is |
|---|---|
| `build_cube.py` | Summarizes an export into one row per month × engine × country × question, with additive counts for every measure. Same rules as the brief: dedupe by `answer_id`, New York dates, plan join. |
| `index.html` | The dashboard page: the measures (as calculations over the summary), the filters and the charts. |
| `preview.py` | Wraps `index.html` in a small stand-in for the dashboard runtime and writes one standalone HTML file that opens offline in any browser. |
| `sample_output/` | Screenshots of the preview: all topics, and focused on Coordinated outfits. |
| `look.json` | Colors, type and corners for light and dark themes, taken from Profound's public site (Inter, near-black and white, orange, purple and mint accents). |

## Rebuilding and previewing

```
python3 -I dashboard/build_cube.py "<export folder>" cube.json
python3 -I dashboard/preview.py cube.json preview.html
```

Open `preview.html` in a browser (it loads d3 from cdnjs; pass `--d3 path/to/d3.min.js` to work fully offline). Add `?topic=Coordinated%20outfits` (or `engine`, `country`, `qt`, `base`, `cur`) to the URL to open it filtered. The page's calculations run unchanged; only the runtime around them is a stand-in.

The live version runs as a Claude data dashboard, which supplies that runtime. To refresh it, rebuild `cube.json` from the new export and replace the dashboard's attached file. Brand and domain names are listed in the page code and must be updated if a new export adds a brand or domain.
