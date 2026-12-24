# Crash Narrative Auditor

A crash report can describe an intersection while the filing says “street.” This tool uses Claude to extract four fields, checks each quote against the narrative and flags differences for review.
In one recorded run, it matched **81.5%** of filed values on the **66.9%** of fields it accepted. Guessing the most common value from earlier filings matched **40.5%** on those same fields.
Across all fields, the gap was just three matches, **968 vs 965** (54.5% vs 54.3%). Waymo filed 365 of 444 rows.

[Explore 20 saved examples](https://crash-narrative-auditor.mjeneidi.com)

## What counted

The model attempted 1,196 of 1,776 fields and left 580 as `not stated`. Six answers had no quote. Two quotes were absent from the narrative. The other 1,188 attempts (99.3%) had exact quotes and allowed labels. A matching quote can still support the wrong interpretation.

All three methods use the same 1,188 accepted fields in the first comparison. The model chooses which fields to attempt. The all-fields comparison counts abstentions and rejected answers as misses, even when the filed value is blank. The keyword rule searches for labels and synonyms.

| Field | Accepted | Model, accepted | Majority, accepted | Keywords, accepted | Model, all | Majority, all | Keywords, all |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Crash partner | 98.6% | 96.3% | 29.9% | 75.1% | 95.0% | 30.0% | 74.3% |
| Roadway type | 56.1% | 65.1% | 58.6% | 39.0% | 36.5% | 73.4% | 22.3% |
| Other party movement | 82.2% | 75.9% | 26.3% | 16.2% | 62.4% | 28.4% | 13.5% |
| Injury severity | 30.6% | 78.7% | 79.4% | 11.8% | 24.1% | 85.6% | 4.3% |

The largest gain was identifying the crash partner. For injury severity, the majority guess won even on accepted fields. The [review queue](site/data/disagreements.json) lists the first 50 rows with disagreements and the most common pairs. Nobody adjudicated the 220 differences. The scores measure agreement with filings, not which account was correct.

## Data and limits

- The [NHTSA ADS incident CSV](https://static.nhtsa.gov/odi/ffdd/sgo-2021-01/SGO-2021-01_Incident_Reports_ADS.csv) contained 1,478 rows with narratives in the October 2026 snapshot. The four reference values come directly from filed columns. The split takes the newest 30% by submission month, breaking ties by report ID, plus all rows from the smallest reporting entity. Its one row was already included.
- The [444 evaluation rows](data/processed/eval_rows.json) span 440 report IDs and 12 reporting entities. Multiple versions count separately. Each majority guess is the most frequent value in [1,010 earlier rows](data/processed/majority.csv). Those rows exclude the cutoff month and any shared report or incident IDs.
- The [saved answers](data/processed/model_results.json) come from one Claude Haiku 5.5 run on 2026-10-12. The prompt supplied IDs and narratives without individual filed answers. The [choice list](data/processed/labels.json) used by the model and keyword rule came from the evaluation rows. This limits what the scores say about unseen categories. New runs build choices from earlier rows.
- [Metrics](data/processed/metrics.json) include per-field 95% bootstrap intervals for all-row model scores. They resample rows, including repeat versions. Run-to-run variation, cash cost and end-to-end latency were not measured here.

## Replay offline

With Python 3.11 and the packages in `requirements.txt` installed, these commands use the saved data without a provider key or model call.

```bash
python -m pytest -q
python scripts/run_baseline.py
python scripts/evaluate.py
python scripts/build_site_data.py
python -m http.server 8000 --bind 127.0.0.1 --directory site
```

Open http://127.0.0.1:8000. The optional live box sends your text and tab-stored key to the selected provider. It displays unchecked output and does not affect scores.

## Run a new extraction

Use a separate copy. The public CSV changes and these commands overwrite the saved data. The model step requires an authenticated Claude CLI and may incur charges. Published results above describe only the saved snapshot.

```bash
python scripts/download_data.py
python scripts/prepare_data.py
python scripts/run_baseline.py
python scripts/run_llm_eval.py
python scripts/evaluate.py
python scripts/build_site_data.py
```

## Credits

NHTSA for the public data and the Project Site Kit for the static site foundation.
