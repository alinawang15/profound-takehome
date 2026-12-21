# Meridian Motion: weekly AI answer brief

A small command-line tool that reads one answer export, checks it, computes the
data dictionary's measures, picks the topic most worth investigating, and writes
a one-page brief the marketing director can take into the weekly meeting.

The director currently spends about three hours a week reading answers and
comparing spreadsheets. This tool replaces that with one command and one page.
The page holds the recommendation, the evidence behind it, the answers to read,
the other topics to watch, and the data-quality checks that say whether to trust
the numbers.

## Setup

- Python 3.9 or later. Standard library only: nothing to install.
- Unzip the export folder. Leave its 12 files as they are.

## Use

```
python3 run_brief.py "<export folder>" --out output
```

Options:

| Option | Meaning |
|---|---|
| `--base`, `--current` | Windows to compare. Use a manifest name (`Period 1`, `Month 4`), a short form (`P1`, `M4`) or dates (`2026-09-01:2026-09-28`). Default: Period 1 vs Period 2. |
| `--recent N` | Compare the latest N days with the N days before them. Useful each week when a new export arrives. |
| `--topic "Coordinated outfits"` | Pin the topic to investigate. Without it, the top-ranked topic is used. |
| `--appendix` | Add the detailed tables (splits by engine, country and question, themes, citations, brands, full ranking, data health) under the brief. |

It runs in about 15 seconds on the 298 MB export.

Run the tests (about 1 second):

```
python3 -m unittest discover -s tests -t .
```

Recount the headline numbers independently and compare them with the tool's output (about 3 seconds; exits with an error if any number differs):

```
python3 checks/independent_recount.py "<export folder>" sample_output/metrics.json
```

## Outputs (in `--out`)

| File | What it is |
|---|---|
| `brief.html` | The brief: about two screens, readable in a few minutes. The pick and why, what to do, what the data cannot say, one chart, a before/after answer pair, other topics to watch, and a short data-quality note. |
| `evidence.csv` | Every current-window answer in the chosen topic that names Meridian Motion: answer ID, date, engine, country, question, position, sentiment, theme, whether it cites the biggest-shift domain, cited domains, and the exact sentence naming the brand. |
| `ranking.csv` | Every topic with all its signals, for anyone who wants to re-sort. |
| `metrics.json` | Every number in the brief, so any figure can be traced. |

`sample_output/` holds the run used for the submission:
`--topic "Coordinated outfits"`, Period 1 vs Period 2.

## First step: deduplicate and check the export

Before any metric, the export is cleaned and checked, because the README warns it is an uncleaned export:

1. **Deduplicate by `answer_id`.** `answers.jsonl` has 263,659 rows but 260,019 unique answer IDs. The 3,640 extra rows are exact copies of an earlier row (checked byte for byte), so they are dropped. Counting them would inflate attempts, answers and mentions.
2. **Date every answer in America/New_York.** All timestamps in this window carry -04:00, so the date part is the local date; any other offset is converted.
3. **Join to the collection plan.** Every unique answer matches exactly one planned key (date, country, engine, question), none falls outside the date range, and each key has at most one answer. Of 271,513 planned collections, 11,494 have no answer (missing) and 9,391 answers are errors. Missing and error are reported separately, and neither counts as the brand being absent.
4. **Verify file checksums** against `checksums.json`.

The brief reports each of these as a pass, warn or fail check, so a new export with problems is flagged before anyone reads the numbers.

## How it works

```
aeo/load.py      read the export, dedupe, join to the plan, run checks
aeo/metrics.py   the data dictionary's measures (pure functions)
aeo/analysis.py  windows, topic ranking, deep dive, data health
aeo/render.py    the HTML brief
run_brief.py     command line; writes the four outputs
tests/           hand-built fixture and unit tests
checks/          independent recount of the headline numbers (shares no code with aeo/)
```

1. **Load and check.** The tool verifies checksums and deduplicates by `answer_id`, confirming that duplicate rows are exact copies. It dates each answer in America/New_York (any offset other than -04:00 is converted) and joins every answer to a planned key. Each check is reported as pass, warn or fail in the brief.
2. **Rank topics.** For each topic, the tool measures three adverse moves for Meridian Motion between the two windows, in percentage points:
   - visibility lost, like for like (the dictionary's matched cell measure);
   - a rise in the negative share of its mentions;
   - a drop in the share of answers citing its own site.

   The score is the largest of the three. Topics with fewer than 200 current answers or fewer than 10 comparable cells sink to the bottom. If no topic moves 3 pp or more, the brief says there is no strong candidate.
3. **Deep dive on one topic.** The tool:
   - computes the monthly trend and dates the change (the single split of the daily series with the biggest before/after gap);
   - splits the change by engine, country, branded vs unbranded, and question;
   - breaks down themes, citation shifts, and a confound check on the domain that shifted most;
   - compares the competitors in the same topic;
   - picks example answers from before and after the change.
4. **Data health.** The tool reports coverage and errors by country, error hotspots (engine × country × topic), and how the plan's engine mix changed. It also compares the pooled and like-for-like change in overall visibility.
5. **Write the brief.** `aeo/render.py` turns the results into the one-page brief, section by section, as described next.

## How the one-page brief is built

Every number and finding on the page comes from the data. The only fixed wording is the suggested next steps and two standing limits, both marked below. "pp" means percentage points; "adverse" means the direction that is bad for Meridian Motion (visibility or own-site citations down, negative share up).

**The driver.** For the chosen topic, the driver is whichever of the three ranking moves is largest: visibility lost (like for like), negative share up, or own-site citations down. The driver decides the lead sentence, the trend line, the change date and which suggestions appear. For Coordinated outfits the driver is negative share.

**Which topic.** The topic given with `--topic`, otherwise the top-ranked topic. Topics are sorted by score, with small-sample topics (under 200 current answers or 10 comparable cells) last.

**1. Header.** The two windows compared and when the brief was generated.

**2. Lead sentence.** The driver's value in the baseline and current windows, the change, and the estimated start date. The start date is the single split of the daily series that best separates before from after, with at least 14 days on each side. When the driver is negative share, a second sentence gives reach: visibility in the topic, and the share of all answers that carry a negative mention of the brand. If no topic moved 3 pp or more, the lead starts by saying there is no strong candidate this week.

**3. Four numbers.** Negative share of mentions, answers with a negative mention, like-for-like visibility change, and successful answers in the topic, each with its baseline. Green is better, red is worse, gray is a change under 1 pp.

**4. Why this topic** (computed; each line appears only when its check passes):

| Line | Rule |
|---|---|
| Broad | Counts the engines, countries and questions whose driver moved 3 pp or more in the adverse direction, out of those with data in both windows. |
| Specific to the brand | Negative driver only. Shown when every other brand's negative share in the same answers moved less than 3 pp. |
| Sudden | Shows the start date. Says the change "holds" only if every monthly window starting on or after that date is on the new side of the midpoint between the before and after averages. |
| Rank | The topic's position by score. If the topic was pinned and is not #1, it names #1. |
| A competitor gained | Shown when a competitor's like-for-like visibility in the topic rose 5 pp or more. |
| Collection | "Not a collection problem" when the topic's current error rate is under 8%; otherwise a caution. |

**5. What the team should do** (rule-based): one of three fixed sets of suggestions, chosen by the driver (negative share up, own-site citations down, or visibility down), with the brand, topic and start date filled in. The line about reading a cited domain appears only when a domain other than the brand's own moved 3 pp or more in the topic. These are starting points I wrote, not conclusions from the data.

**6. What this data cannot tell us:** two fixed limits that always apply (it cannot show why the change happened, or any traffic or sales impact), plus two computed checks:

- **Domain check.** The domain whose share of citations in the topic moved most, excluding the brand's own site (checking own-site citations against themselves would be circular), and only if it moved 3 pp or more. The tool compares the driver for answers that cite it and answers that don't. A gap under 3 pp is reported as "no different", so the domain is a lead, not a cause. A larger gap is reported as a lead to check, not proof.
- **Theme check.** Negative driver only. It compares how much negative mentions grew under each theme label. If the largest and smallest growth multiples are within 1.5× of each other, the rise is reported as spread across all themes; otherwise the theme with the largest rise is named, with the reminder that themes are labels, not verified product facts.

**7. Chart.** The driver and the brand's visibility in the topic, for each of the manifest's six monthly windows.

**8. Before and after.** The "after" answer is the first answer on or after the start date that shows the problem. The "before" answer is the latest earlier answer to the same question on the same engine that does not. Each shows the one sentence naming the brand, with its sentiment and theme label. (`--appendix` shows up to four "after" answers, one per engine.)

**9. Also worth watching.** Up to three other topics scoring 3 pp or more, each with the moves that triggered it: visibility, negative share or own-site citations moving 3 pp or more, a competitor gaining 5 pp or more, an error rate of 8% or more, or a small sample.

**10. Can we trust the numbers?** How many data checks passed, collection coverage by country, and any error hotspot. A hotspot is an engine × country × topic cell with at least 200 attempts and an error rate of at least 8% or twice the overall rate; the brief names the topic and country with the most such cells. It ends with overall visibility pooled vs like for like, and why they differ.

**11. Footer.** Where to find every number (`metrics.json`), every answer behind the pick (`evidence.csv`) and every topic (`ranking.csv`), and the `--appendix` option for the detailed tables.

## Exploratory dashboard

`dashboard/` holds the interactive dashboard used to explore the data and find the issue: every data dictionary measure with filters for windows, engine, country, query type and topic. It is walkthrough material, not the director's weekly output. `dashboard/preview.py` builds an offline copy that opens in any browser, and `dashboard/sample_output/` has screenshots. See `dashboard/README.md`.

## The pick: Coordinated outfits

From 2026-07-29, Coordinated outfits answers describe Meridian Motion negatively three times as often: 11.3% to 33.8% of its mentions. Meridian is also named more often there (47.0% to 53.8% of answers), so 18.2% of all answers in the topic now carry a negative mention of it, up from 5.3%. The change:

- appears on all 8 engines, both countries, and 11 of the 11 questions tracked in both windows;
- is specific to Meridian Motion: the six other brands stay at 8.9 to 9.7% negative in the same answers;
- is a step on one date, not a drift;
- happens where collection is healthy (3.6% errors).

**Why this and not Studio equipment, which ranks first by score (25.1 vs 22.5).**
Studio equipment lost own-site citations (36.8% to 11.7% of answers) and 6.8 pp of visibility to Arcwell Active. That is a strong second candidate and is listed in the brief. Coordinated outfits was chosen for three reasons:

- it reaches more answers (+12.9 pp of all answers carry a negative mention, against -6.8 pp of visibility);
- engines actively warning buyers is harder to recover from than being left out;
- the team can investigate it directly by reading the claims.

The score is a ranking aid, not a measure of business value. That is a judgment for the customer to confirm.

## Assumptions

- **Dates.** America/New_York calendar dates. Every timestamp in this export is -04:00, so no conversion was needed. The code converts any other offset.
- **Windows.** The windows are the manifest's own: two periods, and six roughly 30-day months starting April 29. Calendar months would leave April and October partial.
- **Answers counted.** Brand measures use successful answers only. An error means collection failed, not that the brand was absent.
- **Citations.** References count repeated URLs. Unique occurrences dedupe (answer, URL).
- **Extra measure.** "Answers with a negative mention" (negative mentions ÷ all successful answers) is not in the dictionary. It is labelled as such in the brief.
- **Three-point threshold.** The 3 pp threshold for flagging moves and the 200-answer and 10-cell sample guards are judgment calls. Change them in `analysis.py` and `render.py`.
- **Labels.** Sentiment and theme are the export's annotations, spot-checked against the answer text. They are not re-inferred.
- **Suggested next steps.** These are rule-based templates chosen by what moved, not generated from the answers. A better version would draw them from the claims in the evidence answers.

## How the work was checked

- **Unit tests.** `tests/test_metrics.py` builds a 10-answer export, including duplicates, an error and missing collections, and checks every measure against numbers worked out by hand. One test initially failed because my hand calculation was wrong, not the code; I corrected the expected value with the working shown in the test.
- **Independent recount.** `checks/independent_recount.py` imports nothing from `aeo/`. It re-implements deduplication, period assignment and each formula on its own, recounts the headline numbers straight from the raw file, and compares them with the tool's `metrics.json`:
  - Coordinated outfits negative share: 11.3% to 33.8%;
  - Studio equipment own-site citation: 36.8% to 11.7%;
  - overall visibility: 38.94% to 37.55%;
  - like-for-like change: +0.735 pp over 2,112 cells.

  All eight values match to 0.01 pp. If the tool had a bug in loading, deduplication, dating or a formula, the two would disagree. To confirm the check itself works, I changed one number in a copy of `metrics.json` by 0.5 pp, and the script reported the mismatch and exited with an error.
- **Reading the answers.** I read several full answers to confirm that the sentiment and theme labels match the sentence naming the brand.
- **Other windows.** The tool was run on other windows (`--recent 28`, `M3` vs `M4`) and with an unknown topic, to check that the options and errors behave.
- **Visual check.** The brief was opened in a browser at desktop and phone widths.

## What remains uncertain

- **Cause.** The data shows what engines said, not why. fit-forum.example's share of citations in the topic rose from 12.6% to 29.9% on the same day. But answers citing it are no more negative (33.6%) than answers that don't (34.0%), so the forum is a lead, not a cause.
- **Themes.** Themes cannot point to a product problem. The topic has only three themes (colour coordination, consistent sizing, separate size choices) and the rise is spread evenly across them.
- **Business impact.** There is no traffic, lead, sales or search-volume data, so impact is unknown.
- **Significance.** Answers repeat questions and templates, so they are not independent samples. No significance test is claimed.

## What the customer should do next

1. Read the example answers and `evidence.csv`, and list the exact claims made about Meridian Motion in this topic.
2. Review what the cited fit-forum.example pages say about Meridian Motion sets.
3. Check with Meridian Motion what changed around 2026-07-29: its own set or outfit pages, size guidance, returns, launches or reviews.
4. Act on content only once the claims are checked against real product facts. Then rerun the brief weekly with `--recent 28` to see whether the negative share comes down.

## Unfinished work and what I would do next

- **Thresholds live in the code.** There is no config file for them yet.
- **Change dating finds one step per series.** A series with two changes, or a gradual drift, needs a better method, for example a segmented fit or a rolling comparison.
- **No noise band.** With short windows (`--recent 28`) small moves can rank first. The brief warns when nothing reaches 3 pp, but an empirical noise band would be better, for example the spread of week-to-week changes in stable topics.
- **Filtering.** The ranking is per topic only. A filter for country or engine, or ranking by other tag dimensions (use case, need, budget), is a small change to `rank_topics`.
- **Delivery.** It is run by hand today. Next would be a scheduled run when a new export lands, with the brief emailed or posted to the team's channel.
- **Before using this with a customer:** confirm the scoring rule with the director, agree the thresholds, and validate the sentiment and theme labels against a sample read by a person.

## AI assistance

I used Claude to profile the data, draft the code, tests and this README, and to build the exploratory dashboard in `dashboard/`. I chose the issue, the method, the measures and the thresholds, and I reviewed the outputs. Every headline number was checked against an independent recount and against hand-worked test cases, as described above. One bug found this way (the change-date search compared values in different units and picked the wrong date) was fixed and is covered by a test.
