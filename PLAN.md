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
