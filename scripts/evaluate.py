"""Score every method on the new reports from saved answers. No model calls, no network."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.second_reading import plain_list
from src.data import CORE, read_rows, review_test
from src.judge import NO_INJURY, QUESTION
from src.pipeline import LISTED, listed
from src.predict import fit_predict

DATA = ROOT / "data/processed"
SURE = 0.90  # fixed on development months, see PLAN.md
ROUNDS = 10_000


def interval(values: np.ndarray, groups: list[str], weights: np.ndarray | None = None, seed: int = 0) -> list[float]:
    """95% range of sum(values)/sum(weights), drawing whole incidents with replacement."""
    names = {name: i for i, name in enumerate(dict.fromkeys(groups))}
    index = np.array([names[g] for g in groups])
    weights = np.ones(len(values)) if weights is None else weights
    top, bottom = np.bincount(index, values), np.bincount(index, weights)
    draws = np.random.default_rng(seed).integers(0, len(names), (ROUNDS, len(names)))
    return [round(float(x), 6) for x in np.quantile(top[draws].sum(1) / np.maximum(bottom[draws].sum(1), 1e-9), [0.025, 0.975])]


def right(answers: list[str], rows: list[dict], field: str) -> np.ndarray:
    return np.array([a == row["filed"][field] for a, row in zip(answers, rows, strict=True)], float)


def methods(train: list[dict], test: list[dict], old: list[dict]) -> tuple[dict, dict]:
    """Per method, one right/wrong mark per report and field. Also the full method's probabilities."""
    marks: dict[str, dict[str, np.ndarray]] = {}
    sure = {}
    variants = {
        "words only": dict(use_reading=False, pool=0),
        "without the story's words": dict(use_words=False),
        "without the track record": dict(pool=0),
    }
    for field in CORE:
        common = Counter(row["filed"][field] for row in train).most_common(1)[0][0]
        answers = {"most common answer": [common] * len(test)}
        # A blank filing counts as right for the first version when it skipped the field.
        answers["first version"] = ["No other party" if field == "other_party_movement" and item[field]["answer"] == "not stated"
                                    else item[field]["answer"] for item in old]
        answers["reader alone"] = [row["reading"][field]["answer"] for row in test]
        for name, options in variants.items():
            answers[name] = fit_predict(train, test, field, **options)[0]
        answers["full method"], sure[field] = fit_predict(train, test, field)
        for name, given in answers.items():
            marks.setdefault(name, {})[field] = right(given, test, field)
    return marks, sure


def report(marks: dict, sure: dict, test: list[dict]) -> dict:
    groups = [row["incident_id"] for row in test]
    each = {name: np.mean([fields[f] for f in CORE], axis=0) for name, fields in marks.items()}
    full = each["full method"]
    out = {"reports": len(test), "incidents": len(set(groups)), "fields": len(test) * len(CORE), "methods": {}, "gain_of_full_method_over": {}}
    for name, score in each.items():
        out["methods"][name] = {"all": round(float(score.mean()), 6), "range": interval(score, groups),
                                **{f: round(float(marks[name][f].mean()), 6) for f in CORE}}
        if name != "full method":
            out["gain_of_full_method_over"][name] = {"points": round(float((full - score).mean()), 6), "range": interval(full - score, groups)}
    waymo = np.array([row["entity"].startswith("Waymo") for row in test])
    out["by_company"] = {label: {"reports": int(mask.sum()), **{name: round(float(each[name][mask].mean()), 6) for name in each}}
                         for label, mask in (("Waymo", waymo), ("all others", ~waymo)) if mask.any()}
    p = np.array([sure[f] for f in CORE]).T
    hit = np.array([marks["full method"][f] for f in CORE]).T
    kept = p >= SURE
    out["sure_answers"] = {"cutoff": SURE, "share_of_fields": round(float(kept.mean()), 6), "right": round(float(hit[kept].mean()), 6),
                           "range": interval((hit * kept).sum(1), groups, kept.sum(1).astype(float))}
    bins = np.minimum((p * 10).astype(int), 9)
    table = [{"from": b / 10, "fields": int((bins == b).sum()), "said": round(float(p[bins == b].mean()), 3), "was": round(float(hit[bins == b].mean()), 3)}
             for b in range(10) if (bins == b).any()]
    out["calibration"] = {"bins": table, "average_gap": round(sum(r["fields"] * abs(r["said"] - r["was"]) for r in table) / p.size, 6)}
    return out


def first_version_accepts(old: list[dict], test: list[dict]) -> dict:
    kept = [(item[f]["answer"], row["filed"][f]) for item, row in zip(old, test, strict=True) for f in CORE if item[f]["answer"] != "not stated"]
    return {"share_of_fields": round(len(kept) / (4 * len(test)), 6), "right": round(sum(a == b for a, b in kept) / len(kept), 6),
            "differences_listed": sum(a != b for a, b in kept)}


def average_precision(ranked: list[tuple[str, str]], errors: set[tuple[str, str]], incident: dict[str, str], draws: np.ndarray) -> np.ndarray:
    """One value per draw. draws holds how often each incident was drawn; a claim counts that often."""
    names = {name: i for i, name in enumerate(sorted(set(incident.values())))}
    weight = lambda claims: draws[:, [names[incident[key]] for key, _ in claims]].astype(float)
    hit = np.array([claim in errors for claim in ranked], float)
    w = weight(ranked)
    return (w * hit * np.cumsum(w * hit, 1) / np.maximum(np.cumsum(w, 1), 1e-9)).sum(1) / np.maximum(weight(sorted(errors)).sum(1), 1e-9)


def reader_differs(row: dict) -> set[tuple[str, str]]:
    """What the earlier design would have checked: the small reader has a quoted answer that is not the filed one."""
    out = set()
    for field in QUESTION:
        said, claim = row["filed"][field], row["reading"][field]
        if claim["support"] != "silent" and claim["answer"] not in ("Unknown", said) and not {said, claim["answer"]} <= NO_INJURY:
            out.add((row["key"], field))
    return out


def review(rows: list[dict], doubted: list[dict], plain: list[dict], claims: list[dict]) -> dict:
    """The tool's list against a plain prompt, on labels given blind."""
    incident = {row["key"]: row["incident_id"] for row in rows}
    label = {(c["key"], c["field"]): c["label"] for c in claims}
    errors = {claim for claim, name in label.items() if name == "ruled_out"}
    ids = lambda items: [(x["key"], x["field"]) for x in items]
    scored = [x for x in doubted if "score" in x]
    old_way = set().union(*(reader_differs(row) for row in rows))
    ranked = {"tool": ids(scored), "plain prompt": ids(plain_list(plain)),
              "without the defence step": ids(sorted(scored, key=lambda x: (-x["confidence"], x["key"], x["field"]))),
              "only where the small reader differs": [c for c in ids(scored) if c in old_way]}
    size = len(listed(doubted))
    names = sorted(set(incident.values()))
    rng = np.random.default_rng(0)
    draws = np.vstack([np.ones(len(names), int), rng.multinomial(len(names), np.full(len(names), 1 / len(names)), ROUNDS)])
    ap = {name: average_precision(claims_, errors, incident, draws) for name, claims_ in ranked.items()}

    def share(items: list[tuple[str, str]]) -> dict:
        got = [label[c] for c in items]
        hits = np.array([x == "ruled_out" for x in got], float)
        return {"flags": len(got), "ruled_out": int(hits.sum()), "arguable": got.count("arguable"), "fits": got.count("fits"),
                "precision": round(float(hits.mean()), 6), "range": interval(hits, [incident[key] for key, _ in items])}

    out = {"reports": len(rows), "incidents": len(names), "claims_read": len(claims), "errors_found_by_any": len(errors), "list_size": size,
           "tool": share(ranked["tool"][:size]), "tool_top_25": share(ranked["tool"][:25]),
           "plain_prompt_same_length": share(ranked["plain prompt"][:size]), "plain_prompt_top_25": share(ranked["plain prompt"][:25]),
           "plain_prompt_whole_list": share(ranked["plain prompt"])}
    for source in ("first version list", "tool, only arguable", "tool, below the cut"):
        out[source] = share([(c["key"], c["field"]) for c in claims if source in c["sources"]])
    both = [(c[0], 1.0) for c in ranked["tool"][:size] if c in errors] + [(c[0], -1.0) for c in ranked["plain prompt"][:size] if c in errors]
    per = {row["key"]: 0.0 for row in rows}
    for key, value in both:
        per[key] += value
    gap = np.array(list(per.values()))
    out["more_errors_than_plain_prompt"] = {"count": int(gap.sum()), "range": [round(x * len(gap), 1) for x in interval(gap, [incident[k] for k in per])]}
    out["average_precision"] = {name: {"value": round(float(v[0]), 6), "range": [round(float(x), 6) for x in np.quantile(v[1:], [0.025, 0.975])]} for name, v in ap.items()}
    out["gain_in_average_precision_over"] = {name: {"value": round(float(ap["tool"][0] - v[0]), 6), "range": [round(float(x), 6) for x in np.quantile((ap["tool"] - v)[1:], [0.025, 0.975])]}
                                             for name, v in ap.items() if name != "tool"}
    out["by_question"] = {f: {"errors": sum(g == f for _, g in errors), "tool": sum(c in errors and c[1] == f for c in ranked["tool"][:size]),
                              "plain_prompt_same_length": sum(c in errors and c[1] == f for c in ranked["plain prompt"][:size])} for f in QUESTION}
    off = [row["key"] for row in rows if row["filed"]["engagement"] == "Not engaged"]
    out["filed_not_engaged"] = {"reports": len(off), "ruled_out": sum((key, "engagement") in errors for key in off)}
    waymo = {row["key"] for row in rows if row["entity"].startswith("Waymo")}
    out["by_company"] = {name: share([c for c in ranked["tool"][:size] if (c[0] in waymo) == flag]) for name, flag in (("Waymo", True), ("all others", False))}
    return out


def agreement(first: list[str], second: list[str]) -> dict:
    """Share of claims with the same label twice, and Cohen's kappa, which takes out the agreement expected by chance."""
    same = sum(a == b for a, b in zip(first, second, strict=True)) / len(first)
    chance = sum(first.count(x) * second.count(x) for x in set(first)) / len(first) ** 2
    return {"claims": len(first), "same": round(same, 6), "kappa": round((same - chance) / (1 - chance), 6)}


def planted_errors(planted: list[dict], cut: float) -> dict:
    """cut is the plain prompt's confidence at which its list on the real reports is as long as the tool's."""
    caught = {"tool": [(p["tool_score"] or 0) >= LISTED for p in planted],
              "plain prompt, whole list": [p["plain_prompt_confidence"] is not None for p in planted],
              "plain prompt, same list length": [(p["plain_prompt_confidence"] or 0) >= cut for p in planted]}
    out: dict = {"planted": len(planted), "plain_prompt_cut": cut}
    for name, hits in caught.items():
        gap = np.array(caught["tool"], float) - hits
        out[name] = {"caught": sum(hits), "by_question": {f: [sum(h for h, p in zip(hits, planted) if p["field"] == f), sum(p["field"] == f for p in planted)] for f in QUESTION},
                     "gain_of_tool": round(float(gap.mean()), 6), "range": interval(gap, [p["key"] for p in planted])}
    return out


def main() -> None:
    rows = read_rows(DATA / "reports.jsonl.gz")
    reading = {x["key"]: x["reading"] for name in ("past", "new") for x in read_rows(DATA / f"readings_{name}.jsonl.gz")}
    rows = [{**row, "reading": reading[row["key"]]} for row in rows]
    train, test = ([row for row in rows if row["split"] == name] for name in ("past", "new"))
    old = [x["answers"] for x in read_rows(DATA / "first_version_new.jsonl.gz")]
    metrics = {"filing_match": report(*methods(train, test, old), test), "first_version_accepted": first_version_accepts(old, test)}
    claims = [c for row in test for c in row["reading"].values()]
    quoted = [c for c in claims if c["support"] != "silent"]
    metrics["reader"] = {"answers": len(claims), "with_exact_quote": len(quoted)}
    load = lambda name: json.loads((DATA / name).read_text())
    plain = load("review_plain_prompt.json")
    if (DATA / "second_reading.json").exists():
        first = load("second_reading.json")["claims"]
        metrics["review_list"] = review(review_test(rows), load("review_tool.json"), plain, first)
        if (DATA / "fresh_reading.json").exists():
            fresh = {(c["key"], c["field"]): c["label"] for c in load("fresh_reading.json")["claims"]}
            metrics["review_list_fresh_labels"] = review(review_test(rows), load("review_tool.json"), plain, [{**c, "label": fresh[c["key"], c["field"]]} for c in first])
            metrics["label_agreement"] = agreement([c["label"] for c in first], [fresh[c["key"], c["field"]] for c in first])
    metrics["planted_errors"] = planted_errors(load("planted.json"), plain_list(plain)[len(listed(load("review_tool.json"))) - 1]["confidence"])
    metrics["repeat_run"] = {k: v for k, v in load("repeat.json").items() if not k.startswith("only")}
    metrics["listed_cost_usd"] = json.loads((DATA / "costs.json").read_text())
    (DATA / "metrics.json").write_text(json.dumps(metrics, indent=1) + "\n")
    print(json.dumps(metrics, indent=1))


if __name__ == "__main__":
    main()
