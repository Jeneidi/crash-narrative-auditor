# Crash Narrative Auditor

After a self-driving crash, the company files a form and a written story with the US auto safety agency (NHTSA). Sometimes the two do not match. This tool checks every answer on the form against the story and ranks the ones the story contradicts, each with an exact quote.

**On 849 test reports it raised 79 flags. How many hold up depends on who reads them: 58 for the AI that built this tool, 49 for a fresh AI that saw only NHTSA's definitions.** One plain prompt to the same model, cut to the same 79 flags, got 44 and 47. So the list is useful, but it is not clearly better than a good plain prompt. No person has checked it yet.

[See the flags](https://crash-narrative-auditor.mjeneidi.com)

Example, report 30490-11693. Form: the driving system was not on in the 30 seconds before the crash. Story: "the operator disengaged the automated driving system 7.5 seconds prior to the vehicle mounting the curb".

## Is the list good?

Two AI readings labelled the same 230 shuffled claims, without knowing which method made them. "Held up" means the story rules the filed answer out.

- **Builder's reading.** Claude Opus 5.6, the same AI that wrote this tool and the label rules. It may share the tool's blind spots.
- **Fresh reading.** New Claude Opus 5.6 calls. They saw the story, the filed answer and the text of NHTSA's data dictionary, and none of the tool's rules.

| Held up | Builder's reading | Fresh reading |
| --- | ---: | ---: |
| **This tool, 79 flags** | **58 (73.4%)** | **49 (62.0%)** |
| One plain prompt, same model, first 79 flags | 44 (55.7%) | 47 (59.5%) |
| Lead of the tool (95% range) | +14 (7 to 22) | +2 (-2 to 6) |
| This tool, top 25 | 25 | 24 |
| Plain prompt, top 25 | 22 | 23 |
| Plain prompt, whole list of 169 flags | 63 | 55 |
| First version of this tool, 40 random flags | 1 | 1 |
| Ranking score, this tool | 0.867 | 0.790 |
| Ranking score, plain prompt | 0.735 | 0.811 |
| Gain in ranking score (95% range) | 0.131 (0.045 to 0.227) | -0.021 (-0.105 to 0.066) |

- **The lead over the plain prompt is not proven.** It is clear in the builder's reading and gone in the fresh one. The two readings gave the same label to 73.5% of the claims (kappa 0.57).
- The gain over the first version is large in both. That version listed almost only noise.
- The ranking score is average precision over each method's full ranking, not only its first 79 flags. For the tool that is 101 scored answers, 22 of them below the cut. 1.0 means every error is found and listed before any false alarm. It was the main measure in the plan.
- The plan also asked for at least 75% of the flags to hold up. Neither reading reaches that.
- Taking out the defence step lowers the ranking score by 0.059 (0.010 to 0.125) in the builder's reading and 0.010 (-0.055 to 0.083) in the fresh one. So its value is not proven either. Checking only where a small AI reader disagrees with the form, as an earlier version did, lowers it by 0.210 (0.103 to 0.323) and 0.088 (-0.024 to 0.204).
- The most common error is about the driving system. NHTSA asks if it was on at any time in the 30 seconds before the crash. 26 reports say no. The story rules that out in 18 of them in the builder's reading and in 11 in the fresh one. Most of the stories say a driver took over but not how many seconds before the contact. That is where the readings differ most.

**Planted errors.** We put a wrong answer in 210 reports, 30 for each question. This needs no reader, so it does not depend on the labels.

| Question | This tool | Plain prompt, whole list |
| --- | ---: | ---: |
| What it hit | 27 | 28 |
| Road type | 17 | 18 |
| Other party's movement | 26 | 26 |
| Injury | 2 | 2 |
| The car's own movement | 23 | 27 |
| Towing | 14 | 17 |
| Driving system on | 28 | 28 |
| **All 210** | **137** | **146** |

The plain prompt's long list catches more planted errors: 4.3 points (0.5 to 8.6). Cut at the confidence that gives it 79 flags on the real reports, it catches 125, 5.7 points fewer than the tool (1.9 to 10.0). That last comparison was added after the test, so treat it as a hint.

## How it works

1. Claude Sonnet 5.6 compares every definite answer to seven questions with the story, using NHTSA's definitions. It must quote the words that settle it. Code drops a flag whose quote is not in the story word for word.
2. A second call argues for the company.
3. Flags are ranked by the confidence of the check times the weakness of the defence. A score of 55 or more goes on the list.

## Audit a new file

Needs a logged-in Claude CLI. At list price 849 reports cost $5.51.

```bash
curl -O https://static.nhtsa.gov/odi/ffdd/sgo-2021-01/SGO-2021-01_Incident_Reports_ADS.csv
python scripts/audit_file.py SGO-2021-01_Incident_Reports_ADS.csv review.csv --month NOV-2026
```

It checks only the last version of each report, so answers the company has corrected are left alone.

## A separate feature: guess what a company will file

This does not make or rank the flags. From the story alone it predicts four answers on the form. The test had 2,052 answers from 513 newer reports, 508 crashes. A skipped answer counts as wrong.

| Method | All four | What it hit | Road type | Other party's movement | Injury |
| --- | ---: | ---: | ---: | ---: | ---: |
| **This tool** | **85.0%** | 92.2% | 78.9% | 73.7% | 95.1% |
| Text model on the story's words (best simple rival) | 78.9% | 84.4% | 72.9% | 67.3% | 91.2% |
| AI reader alone, with NHTSA's definitions | 75.9% | 92.6% | 70.4% | 71.3% | 69.2% |
| First version of this tool | 53.2% | 91.4% | 40.5% | 65.7% | 15.0% |
| Always the most common answer | 49.1% | 26.7% | 58.7% | 25.9% | 85.0% |

- Claude Haiku 5.5 reads the story without the form. A logistic regression on its answers and the story's words learns from past reports what companies file.
- Gain over the text model: 6.0 points (95% range 4.4 to 7.7). Gain over the first version: 31.8 points (29.7 to 33.9).
- At 90% sure or more, which is 67.9% of answers, it is right 95.1% of the time. Trust only that group. In the middle it is too sure: when it said about 75%, it was right 61% of the time.
- Taking parts out: without the AI reader it loses 6.0 points (4.4 to 7.7), without the story's words 1.9 (1.0 to 2.8). The reader's track record adds nothing clear (0.1, range -0.5 to 0.8).

## Redo the scores offline

Python 3.11. No AI account needed.

```bash
python -m pip install -r requirements.txt
python -m pytest -q
python scripts/evaluate.py
python scripts/build_site_data.py
python -m http.server 8000 --bind 127.0.0.1 --directory site
```

`scripts/run_models.py` repeats the model calls and `scripts/fresh_reading.py` the fresh labels. `scripts/prepare_data.py` shows how the files were joined.

## Test rules

- Review list: 849 reports received from June 2025 to March 2026. The rules and the cut-off of the check were worked out only on reports from April 2026 onward.
- Guessing feature: trained on 1,478 rows from the October 2026 file, tested on rows from the 15 December 2026 release. No report ID or crash ID is in both.
- [PLAN.md](PLAN.md) was committed before each test. Each test ran once. The first test of the review list failed an outside check, so the method changed and a new test was drawn. PLAN.md has the story. The fresh labels were planned, with a promise to publish them whatever they said, before they were made.
- Ranges redraw whole crashes, not rows.

## Limits

- **No person has checked the flags.** Both readings are by Claude Opus 5.6, from the same maker as the checking model. The labels are in [second_reading.json](data/processed/second_reading.json) (builder) and [fresh_reading.json](data/processed/fresh_reading.json) (fresh, with a reason for each).
- Four of the builder's labels broke its own written rule and were corrected after an outside check. That took four confirmed errors off the tool's list and one off the plain prompt's first 79.
- 21 or 30 of the 79 flags can be defended, depending on the reading. Most are about road type near intersections, overlapping movements or the 30-second question.
- It misses errors the story does not mention, above all injuries: 2 of 30 planted.
- Runs differ a little. A second run on 60 reports raised 38 of the same 42 flags, and 2 others.
- Waymo filed 724 of the 849 reports. On the other companies 15 of 22 flags held up in both readings.
- A flag means the form and the story disagree. The story can be the wrong one.
- Matching the form is not the same as being true. Companies answer the same situation in different ways.

## Credits

Reports and definitions: [NHTSA Standing General Order 2021-01](https://www.nhtsa.gov/laws-regulations/standing-general-order-crash-reporting), US government public data. Site: Project Site Kit.
