# Crash Narrative Auditor

After a self-driving crash, the company files a form and a written story with the US auto safety agency (NHTSA). Sometimes the two do not match. This tool reads the story, checks it against the form, and ranks the filed answers that the story contradicts.

**On 513 newer reports it raised 37 flags. In a blind second reading 24 of the top 25 held up, and 28 of all 37 (75.7%).** The first version of this tool listed 291 differences in no order, and 4 of a random 50 held up.

[See the flags](https://crash-narrative-auditor.mjeneidi.com)

Example, report 30270-17432. Form: the car was turning left and hit a heavy truck. Story: it was stopped and a passenger car hit it from behind.

## Can it tell a normal answer from an odd one?

The test: predict what the company filed for four questions, from the story alone. 2,052 answers, 508 crashes. A skipped answer counts as wrong.

| Method | All four | What it hit | Road type | Other party's movement | Injury |
| --- | ---: | ---: | ---: | ---: | ---: |
| **This tool** | **85.0%** | 92.2% | 78.9% | 73.7% | 95.1% |
| Text model on the story's words (best simple rival) | 78.9% | 84.4% | 72.9% | 67.3% | 91.2% |
| AI reader alone, with NHTSA's definitions | 75.9% | 92.6% | 70.4% | 71.3% | 69.2% |
| First version of this tool | 53.2% | 91.4% | 40.5% | 65.7% | 15.0% |
| Always the most common answer | 49.1% | 26.7% | 58.7% | 25.9% | 85.0% |

- Gain over the first version: 31.8 points (95% range 29.7 to 33.9). Gain over the text model: 6.0 points (4.4 to 7.7).
- When the tool is at least 90% sure, which is 67.9% of answers, it is right 95.1% of the time. The first version answered 64.4% and got 78.0% of those right.
- Taking parts out: without the AI reader it loses 6.0 points (4.4 to 7.7), without the story's words 1.9 (1.0 to 2.8). Without the reader's track record it loses 0.1 (-0.5 to 0.8), so that part shows no clear gain.

## How it works

1. Claude Haiku 5.5 reads the story without seeing the form. It answers each question with a quote. Code drops any answer whose quote is not in the story word for word.
2. A logistic regression learns from past reports what companies file for such a story, and gives a probability.
3. Where the reader and the form differ, Claude Sonnet 5.6 judges the filed answer against NHTSA's definitions. It covers seven questions: the four above, the car's own movement, towing, and whether the driving system was on.
4. A second call argues for the company. Flags are ranked by the judge's confidence times the weakness of that defence.

Steps 1, 3 and 4 make the flags. Step 2 gives the expected answer and its probability.

## Audit a new file

Needs a logged-in Claude CLI. At list price the 513 reports cost $1.97.

```bash
curl -O https://static.nhtsa.gov/odi/ffdd/sgo-2021-01/SGO-2021-01_Incident_Reports_ADS.csv
python scripts/audit_file.py SGO-2021-01_Incident_Reports_ADS.csv review.csv --month NOV-2026
```

## Redo the scores offline

Python 3.11. No AI account needed.

```bash
python -m pip install -r requirements.txt
python -m pytest -q
python scripts/evaluate.py
python scripts/build_site_data.py
python -m http.server 8000 --bind 127.0.0.1 --directory site
```

`scripts/run_models.py` repeats the model calls. `scripts/prepare_data.py` shows how the split was made.

## Test rules

- Training and every choice used 1,478 rows from the NHTSA file of October 2026. The test rows come from the 15 December 2026 release. No report ID or crash ID is in both.
- [PLAN.md](PLAN.md) was committed before the test ran. The test ran once.
- Ranges redraw whole crashes, not rows.

## Limits

- **No person has checked the flags.** The second reader was Claude Opus 5.6. It saw 113 shuffled claims without source or tool answer. It comes from the same maker as the judge, and its labels on older reports helped shape the judge's rules. The labels are in [second_reading.json](data/processed/second_reading.json).
- The range for all 37 flags is wide: 61.1% to 88.9%. For the top 25 it is 87.0% to 100%.
- A flag means the form and the story disagree. The story can be the wrong one.
- It misses errors the story is silent about. We swapped one filed answer for a wrong one in 150 reports, and it caught 96. It caught 37 of 37 wrong crash partners but 10 of 37 wrong injury levels.
- Waymo filed 399 of the 513 rows. The match is 86.3% there and 80.3% on the other companies.
- The first version was run again for this test. On its own old rows, a repeat matched 49.5%, not the 54.5% first published, so its score moves between runs.
- Matching the form is not the same as being true. Companies answer the same situation in different ways, above all for road type.

## Credits

Reports and definitions: [NHTSA Standing General Order 2021-01](https://www.nhtsa.gov/laws-regulations/standing-general-order-crash-reporting), US government public data. Site: Project Site Kit.
