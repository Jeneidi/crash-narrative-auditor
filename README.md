# Crash Narrative Auditor

After a self-driving crash, the company files a form and a written story with the US auto safety agency (NHTSA). Sometimes the two do not match. This tool checks every answer on the form against the story and ranks the ones the story contradicts, each with an exact quote.

**On 849 test reports it raised 79 flags. In a blind second reading by another AI, 62 held up (78.5%), including all of the top 25.** One plain prompt to the same model, cut to the same 79 flags, got 45.

[See the flags](https://crash-narrative-auditor.mjeneidi.com)

Example, report 30490-11693. Form: the driving system was not on in the 30 seconds before the crash. Story: "the operator disengaged the automated driving system 7.5 seconds prior to the vehicle mounting the curb".

## Is the list good?

A second AI read every flag from both lists, shuffled, without knowing the source. "Held up" means the story rules the filed answer out. All methods together found 70 such errors.

| Method | Flags | Held up | Top 25 | Ranking score |
| --- | ---: | ---: | ---: | ---: |
| **This tool** | 79 | **62 (78.5%)** | 25 | **0.892** |
| One plain prompt, same model, same list length | 79 | 45 (57.0%) | 22 | |
| One plain prompt, whole list | 169 | 66 (39.1%) | 22 | 0.722 |
| First version of this tool, random sample | 40 | 1 (2.5%) | | |

- The ranking score is average precision: 1.0 means every error is found and listed before any false alarm. It was the main measure in the plan. The gain over the plain prompt is 0.170 (95% range 0.081 to 0.265).
- At the same length the tool has 17 more confirmed errors (range 9 to 26).
- The plain prompt's whole list finds 4 more errors, but a reviewer has to read 90 more flags to get them.
- Taking parts out: without the defence step the score drops by 0.055 (0.009 to 0.119). Checking only where a small AI reader disagrees with the form, as an earlier version did, drops it by 0.258 (0.155 to 0.369).
- The most common error is about the driving system. NHTSA asks if it was on at any time in the 30 seconds before the crash. 26 reports say no. In 22 of them the story has the system on at contact or until a driver took over just before it.

**Planted errors.** We put a wrong answer in 210 reports, 30 for each question. This needs no second reader.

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

The plain prompt's long list catches more planted errors: 4.3 points (0.5 to 8.6). Cut at the confidence that gives it 79 flags on the real reports, it catches 125, 5.7 points fewer than the tool (1.9 to 10.0). That last comparison was added after the test.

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

`scripts/run_models.py` repeats the model calls. `scripts/prepare_data.py` shows how the files were joined.

## Test rules

- Review list: 849 reports received from June 2025 to March 2026. The rules and the cut-off of the check were worked out only on reports from April 2026 onward.
- Guessing feature: trained on 1,478 rows from the October 2026 file, tested on rows from the 15 December 2026 release. No report ID or crash ID is in both.
- [PLAN.md](PLAN.md) was committed before each test. Each test ran once. The first test of the review list failed an outside check, so the method changed and a new test was drawn. PLAN.md has the story.
- Ranges redraw whole crashes, not rows.

## Limits

- **No person has checked the flags.** The second reader was Claude Opus 5.6, from the same maker as the checking model. It labelled 230 shuffled claims by rules written before the test. The labels are in [second_reading.json](data/processed/second_reading.json).
- 17 of the 79 flags can be defended. Most are about road type near intersections or overlapping movements.
- It misses errors the story does not mention, above all injuries: 2 of 30 planted.
- Runs differ a little. A second run on 60 reports raised 38 of the same 42 flags, and 2 others.
- Waymo filed 724 of the 849 reports. On the other companies 16 of 22 flags held up.
- A flag means the form and the story disagree. The story can be the wrong one.
- Matching the form is not the same as being true. Companies answer the same situation in different ways.

## Credits

Reports and definitions: [NHTSA Standing General Order 2021-01](https://www.nhtsa.gov/laws-regulations/standing-general-order-crash-reporting), US government public data. Site: Project Site Kit.
