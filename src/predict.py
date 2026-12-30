"""Predict what a company will file, with a probability, from past filings, the story and the reader's answer."""
from __future__ import annotations

from collections import Counter

import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import FunctionTransformer

FLOOR = 1e-3
POOL = 0.3  # weight of the reader's track record against the text model, chosen on development months
SMOOTH = 10


def _texts(items):
    return [item["narrative"] for item in items]


def _claims(items):
    return [{f"{field}={claim['answer']}": 1.0 if claim["support"] != "silent" else 0.3
             for field, claim in item["reading"].items()} for item in items]


def text_model(use_reading: bool = True, use_words: bool = True) -> Pipeline:
    parts = []
    if use_words:
        parts.append(("words", Pipeline([("pick", FunctionTransformer(_texts)),
                                         ("tfidf", TfidfVectorizer(ngram_range=(1, 3), min_df=2, sublinear_tf=True))])))
    if use_reading:
        parts.append(("reading", Pipeline([("pick", FunctionTransformer(_claims)), ("onehot", DictVectorizer())])))
    return Pipeline([("features", FeatureUnion(parts)), ("model", LogisticRegression(C=10, max_iter=5000))])


def track_record(train: list[dict], test: list[dict], field: str, classes: list[str]) -> np.ndarray:
    """How often each filed answer followed each reader answer in past reports, smoothed."""
    said = [item["reading"][field]["answer"] for item in train]
    filed = [item["filed"][field] for item in train]
    pairs, totals, counts = Counter(zip(said, filed)), Counter(said), Counter(filed)
    right = sum(a == b for a, b in zip(said, filed)) / len(train)
    prior = np.array([counts[name] + 0.5 for name in classes])
    prior /= prior.sum()
    table = np.full((len(test), len(classes)), 1e-9)
    for i, item in enumerate(test):
        answer = item["reading"][field]["answer"]
        table[i] += np.array([pairs[answer, name] for name in classes]) + SMOOTH * (1 - right) * prior
        table[i, classes.index(answer)] += SMOOTH * right
    return table / table.sum(1, keepdims=True)


def fit_predict(train: list[dict], test: list[dict], field: str, use_reading=True, use_words=True, pool=POOL) -> tuple[list[str], list[float]]:
    """The most likely filed answer per test report and its probability. Test filings are never read."""
    model = text_model(use_reading, use_words).fit(train, [item["filed"][field] for item in train])
    known = [str(name) for name in model.classes_]
    table = model.predict_proba([{"narrative": item["narrative"], "reading": item["reading"]} for item in test])
    classes = known
    if pool:
        classes = sorted(set(known) | {item["reading"][field]["answer"] for item in test})
        wide = np.full((len(test), len(classes)), FLOOR)
        wide[:, [classes.index(name) for name in known]] = np.maximum(table, FLOOR)
        table = np.exp((1 - pool) * np.log(wide) + pool * np.log(track_record(train, test, field, classes)))
        table /= table.sum(1, keepdims=True)
    best = table.argmax(1)
    return [classes[i] for i in best], [float(table[row, i]) for row, i in enumerate(best)]
