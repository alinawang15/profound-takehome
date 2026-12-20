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
| `look.json` | Colors, type and corners for light and dark themes, taken from Profound's public site (Inter, near-black and white, orange, purple and mint accents). |

## Rebuilding

```
python3 -I dashboard/build_cube.py "<export folder>" cube.json
```

The page runs as a Claude data dashboard: it uses that environment's data
loader and drawing helpers (`dash.*`, d3), so `index.html` does not open on its
own in a browser. To refresh it, rebuild `cube.json` from the new export and
replace the dashboard's attached file. Brand and domain names are listed in the
page code and must be updated if a new export adds a brand or domain.
