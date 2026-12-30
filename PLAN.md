# Plan, written before the final test was run

## Where the project stood
The October 2026 version matched 81.5% of filed answers on the 66.9% of fields it accepted. Over all fields it matched 54.5%. Always guessing the most common earlier answer matched 54.3%. Its review list held every difference, unranked, and nobody had checked it. Re-running `scripts/evaluate.py` at commit 6b5cc90 gave the same numbers.

## Primary measure
Share of all filed answers matched, over four fields (what the car hit, road type, other party's movement, injury severity), on reports that did not exist in the file the method was built on. A skipped field is a miss. If the company left the movement blank, "no other party" counts as right, and so does a skip by the first version. That rule helps the first version.

## Second measure
Precision of the review list: of the filed answers the tool says are wrong, how many are ruled out by the company's own story.

## Data
- Past, 1,478 rows: the NHTSA automated driving file downloaded on 12 October 2026. It holds reports NHTSA had received by 17 August 2026. All design choices, training and thresholds use only these rows, with the later months as the development test. The old 444-row test is part of this and is spent.
- New, 513 rows from 508 incidents: the NHTSA release of 15 December 2026, keeping only reports whose report ID and incident ID appear in neither the past file nor the 2021 to 2025 archive. Three more rows were shown on screen during the download and are left out. Only counts by month, company and report type have been looked at.
- Every past answer was public before the first new report was published.

## Method
1. A small model (`claude-haiku-5-5`) reads each story without the filed answers. It gives one answer per question, says if the story states it, and copies a quote. Code drops any claim whose quote is not in the story word for word. The answer lists and definitions come from NHTSA's data dictionary.
2. A text model learns from past filings which answer companies file. It sees the story's words and the reader's answers. It is pooled with the reader's track record (weight 0.3, chosen on development months). It gives a probability. Answers at 0.90 or more are "sure".
3. A stronger model (`claude-sonnet-5-6`) checks the fields where the reader and the form differ, plus three more (the car's own movement, towing, whether the system was on). It says contradicted, arguable or fine, with a quote. A second call argues for the company. Flags are ranked by confidence times the chance that the defence fails.

## Rivals on the same rows
The most common past answer. The first version, with its own prompt, model, batch size and answer list. A repeat run on its own 444 old rows matched 49.5%, not the published 54.5%, so its single October run was a lucky one or the model's behaviour has moved. The reader alone with the NHTSA definitions (a plain strong prompt). A text model on the story's words with no language model (the best simple rival). The full method with each part taken out.

## Final test
Run once. 95% intervals on paired differences come from 10,000 draws of whole incidents.

Second reading: all flags (the top 100 if there are more), 50 random differences from the first version's list, and 30 random filed answers that the judge checked and did not flag. They are shuffled. The second reader sees the story, the question and the filed answer, not the source or the tool's answer. The second reader is Claude Opus 5.6, a third model. No person takes part, and the README must say so. Labels:
- ruled_out: the story states facts that cannot be true together with the filed answer under NHTSA's definitions.
- arguable: another answer fits better, but the filed one can be defended.
- fits: the filed answer agrees with the story or the story does not settle it.

Planted errors: in 150 random new reports one filed answer is swapped for another real answer. The share caught estimates how much the list misses.

## What counts as a win
- The gain over the first version and over the most common answer is above 20 points, and the lower end of the gain over the words-only model is above zero.
- At least 75% of flags are ruled out, and the range for the difference from the first version's list is above zero.

## Tried on development months and dropped
- Adding 1,200 archive reports from 2024 and 2025 as training: +0.1 points with all past data. Not worth the extra files.
- Giving the text model the company name: no gain beyond noise.
- Sonnet as the reader on 80 reports: similar match, about seven times the cost.
- The judge without the defence step: 17 of 25 flags were ruled out on a blind development sheet. The prompt then got clearer rules, and the defence step was added.

## Spend
Cap $20 at list price. $6.70 used before the final test.

## After the test
Added after the run. Both wins were met. Gain over the first version 31.8 points (29.7 to 33.9), over the most common answer 35.9 (33.7 to 38.2), over the words-only model 6.0 (4.4 to 7.7). 28 of 37 flags were ruled out (75.7%), 67.7 points more than the first version's list (51.8 to 81.9). No method, prompt or threshold changed after the plan was committed. Total model spend about $10.60 at list price.

# Second round, for the review list. Written before its test was run

## Why
A second checker found two faults in the review list above.
- The small reader decided what got checked. When it agreed with a wrong form, nobody looked again. The list caught 5 of 15 reports filed "Not engaged" whose story puts the driving system on just before the crash, and skipped 10 of the same kind.
- The only rival for the list was the weak first version. One plain prompt to the same strong model, with the story and the whole form, found every confirmed error on our list and more.

The 513 newer reports are now spent for the review list. They were used to work out the change below. The prediction results (85.0%) are not affected: nothing in that method changed.

## The change
- The strong model now checks every definite filed answer against the story. The small reader no longer takes part in the audit.
- The rule for the driving system covers the whole 30 seconds before contact, as in NHTSA's dictionary, and says so in plain words.
- A flag needs "contradicted" and a score of 55 or more. Score = confidence times the weakness of the best defence.

On the 513 spent reports the list has 51 flags. 44 are ruled out by the story, all 44 that any method found. The plain prompt cut to 51 flags has 40.

## Test
849 reports, 848 crashes, received by NHTSA from June 2025 to March 2026, the last version of each (`review_test` in `src/data.py`). The audit's rules and cut-off came only from reports of April 2026 onward. These older reports trained the text model of the prediction feature, which plays no part in the audit. Only counts of their filed answers have been looked at. 125 come from companies other than Waymo.

Rivals on the same reports: the plain prompt (`src/plain_prompt.py`, the checker's text word for word) with the same model, and the first version. The plain prompt's flags on answers filed "Unknown" or "Other" are taken out first, because the tool never asks about those. That helps the plain prompt. Parts taken out of the tool: the defence step, and the old rule that only differences with the small reader get checked.

## Second reading
Claude Opus 5.6 labels every flag of the tool and of the plain prompt, every contradicted answer below the cut, 40 random entries of the first version's list and 30 random answers the tool called arguable. The sheet is shuffled and shows no source and no tool answer. No person takes part. The labels are the ones above, with these rules fixed now:
- Filed "Not engaged" is ruled out when the story has the system on and a takeover in the run of events that ends in the contact. It is arguable when other events lie between the takeover and the contact.
- An AV parked at the curb filed as Street is arguable. So is an AV waiting at or near an intersection filed as Street. Inside a parking lot or its driveway filed as Street is ruled out.
- "Proceeding Straight" for a vehicle that changed lanes just before is arguable, unless the story has it still changing lanes at contact and never going straight.
- Stopped or parked, passing or changing lanes, turning or entering traffic: arguable when the story leaves room.
- A vehicle type is ruled out only when the story names another type for the vehicle that touched the AV first.

## Measures and what counts as a win
1. Main: average precision, which rewards putting confirmed errors first and finding all of them. All confirmed errors from all methods count as the errors to find. Win: the range of the gain over the plain prompt is above zero.
2. The number of confirmed errors in the tool's list and in the plain prompt's list cut to the same length.
3. At least 75% of the tool's list is ruled out.
4. Planted errors: 210 reports, 30 for each of the seven questions, one filed answer swapped for another real one. Share caught by the tool's list and by the plain prompt's whole list.

Ranges redraw whole crashes 10,000 times. The test runs once. If the method changes after it, a new test is needed.

## Spend
Cap $20 for this round. $5.10 used before this test. The test should cost about $13.

## After the second test
Added after the run. Both win rules were met. Average precision 0.892 against 0.722 for the plain prompt, gain 0.170 (0.081 to 0.265). 62 of 79 flags ruled out (78.5%), against 45 for the plain prompt at the same length, 17 more (9 to 26). Planted errors: the tool caught 137 of 210, the plain prompt's whole list 146, so there the plain prompt did better. No prompt, rule or cut-off changed after the plan was committed. Added after the test, for reporting only: the plain prompt's planted errors at the confidence that gives it 79 flags (125), and a repeat run on 60 reports (38 of 42 flags came back). Spend of this round: about $19.50 at list price.

# Third round, the labels. Written before the new label calls were made

## Why
A third checker passed the method and found three faults in how it is reported.
- The labels of the second test came from Claude Opus 5.6, the same AI that wrote the tool's prompts and the label rules. The README called it "another AI". The tool's prompt also spells out how to read the 30-second question about the driving system, and the plain prompt never got that rule.
- Four labels break the rule fixed above. In 30270-13551, 30270-13397, 30410-11857 and 30270-13854 other events lie between the takeover and the contact, so "Not engaged" is arguable, not ruled out.
- The checker's own fresh labels gave a smaller lead: 56 against 49 confirmed errors at 79 flags.

## What changes
Only labels and reporting. The tool, its prompts, the cut-off, the plain prompt, the saved answers and the 230 claims stay as they are.
1. The four labels become arguable. The file keeps the first label next to each. This was decided after seeing the results, and it counts against the tool.
2. `scripts/fresh_reading.py` labels the same 230 claims again. New Claude Opus 5.6 calls see the story, the filed answer, the text of NHTSA's data dictionary for that question and the three label names. They do not see the tool's rules, the label rules above, the sources or the first labels. The claims are shuffled again. It runs once.

## How it is reported, fixed now
Both sets are shown side by side, in the README and on the site, whatever the second one says. The short texts use the set with the smaller lead over the plain prompt. The bars of the second test are checked again on both sets, also when they are missed.

## Spend
Cap $4 for this round at list price.

## After the third round
Added after the run. The labels were made once, cost $1.69, and nothing was rerun.

| | Builder's reading, four labels corrected | Fresh reading |
| --- | ---: | ---: |
| Tool, 79 flags | 58 | 49 |
| Plain prompt, first 79 flags | 44 | 47 |
| Lead | 14 (7 to 22) | 2 (-2 to 6) |
| Gain in average precision | 0.131 (0.045 to 0.227) | -0.021 (-0.105 to 0.066) |

- Bar 1, a gain in average precision with a range above zero: met in the builder's reading, missed in the fresh one.
- Bar 3, at least 75% of the list ruled out: missed in both (73.4% and 62.0%). The 78.5% reported above came from the uncorrected labels.
- So the lead over the plain prompt is not proven. The README and the site say so. The checker's fresh labels, made with this project's own short version of the definitions, lie between the two: 56 against 49.
- The two readings gave the same label to 73.5% of the claims, kappa 0.57.
- What would settle it: labels by a person. That has not been done.
