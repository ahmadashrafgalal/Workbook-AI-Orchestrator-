"""The built-in document classifier: character n-gram TF-IDF with softmax regression.

It trains in seconds on a CPU from a handful of samples per type, and character n-grams tolerate the
occasional wrongly read letter. A softmax must always choose one of the known types, so a second check
(`known`) compares the document with the training samples: a paper unlike all of them is reported as
unrecognised however confident the softmax is.
"""

import math
from collections import Counter
from dataclasses import dataclass

import numpy as np

from workbook.infrastructure.textnorm import normalize

MAX_FEATURES = 3000
_STEPS, _RATE, _L2 = 300, 5.0, 1e-3


@dataclass(frozen=True)
class Prediction:
    type: str
    confidence: float  # the softmax probability of `type`
    known: bool
    scores: dict[str, float]


def _ngrams(text: str) -> Counter[str]:
    grams: Counter[str] = Counter()
    for word in normalize(text).split():
        if word.isdigit():
            word = "#" * min(len(word), 14)  # numbers differ per person; only their length is characteristic
        padded = f" {word} "
        for n in (3, 4):
            grams.update(padded[i : i + n] for i in range(max(1, len(padded) - n + 1)))
    return grams


def _vectors(docs: list[Counter[str]], vocab: dict[str, int], idf: np.ndarray) -> np.ndarray:
    x = np.zeros((len(docs), len(vocab)))
    for row, grams in enumerate(docs):
        for gram, count in grams.items():
            if (col := vocab.get(gram)) is not None:
                x[row, col] = (1 + math.log(count)) * idf[col]
    norms = np.linalg.norm(x, axis=1, keepdims=True)
    return x / np.where(norms == 0, 1, norms)


def _softmax(z: np.ndarray) -> np.ndarray:
    e = np.exp(z - z.max(axis=1, keepdims=True))
    return e / e.sum(axis=1, keepdims=True)


def _fit(docs: list[Counter[str]], y: np.ndarray, classes: int) -> tuple[dict[str, int], np.ndarray, np.ndarray]:
    df = Counter(g for d in docs for g in d)
    vocab = {g: i for i, (g, _) in enumerate(sorted(df.items(), key=lambda kv: (-kv[1], kv[0]))[:MAX_FEATURES])}
    idf = np.array([math.log((1 + len(docs)) / (1 + df[g])) + 1 for g in vocab])
    x = _vectors(docs, vocab, idf)
    x1 = np.hstack([x, np.ones((len(docs), 1))])
    target = np.eye(classes)[y]
    # Each type weighs the same however many samples it has.
    weight = (1 / np.bincount(y, minlength=classes).clip(1))[y][:, None] / classes
    w = np.zeros((x1.shape[1], classes))
    for _ in range(_STEPS):
        w -= _RATE * (x1.T @ ((_softmax(x1 @ w) - target) * weight) + _L2 * w)
    return vocab, idf, w


def folds(groups: list[str]) -> np.ndarray:
    """Leave-one-out for small sets, otherwise 10 folds with every group spread evenly over them."""
    n = len(groups)
    if n <= 40:
        return np.arange(n)
    fold = np.empty(n, dtype=int)
    fold[sorted(range(n), key=lambda i: groups[i])] = np.arange(n) % 10
    return fold


def train(samples: list[tuple[str, str]]) -> tuple[dict, dict]:
    """Learn from (text, type) pairs. Returns (artifact, metrics); metrics are cross-validated."""
    types = sorted({t for _, t in samples})
    y = np.array([types.index(t) for _, t in samples])
    docs = [_ngrams(text) for text, _ in samples]
    vocab, idf, w = _fit(docs, y, len(types))
    x = _vectors(docs, vocab, idf)

    # How similar is each sample to its nearest neighbour of the same type? The least similar one sets the floor.
    similarity = x @ x.T
    np.fill_diagonal(similarity, -1)
    nearest = [float(similarity[i][y == y[i]].max()) for i in range(len(y))]
    floors = {t: 0.8 * min(n for n, c in zip(nearest, y, strict=True) if c == k) for k, t in enumerate(types)}

    # Cross-validation: train without some samples, then ask for their types.
    fold = folds([types[k] for k in y])
    confusion = {t: Counter() for t in types}
    for k in range(int(fold.max()) + 1):
        rest, held = np.flatnonzero(fold != k), np.flatnonzero(fold == k)
        v, f, ww = _fit([docs[j] for j in rest], y[rest], len(types))
        scores = np.hstack([_vectors([docs[j] for j in held], v, f), np.ones((len(held), 1))]) @ ww
        for j, guess in zip(held, scores.argmax(axis=1), strict=True):
            confusion[types[y[j]]][types[int(guess)]] += 1

    artifact = {
        "types": types,
        "vocab": list(vocab),
        "idf": np.round(idf, 5).tolist(),
        "weights": np.round(w, 5).tolist(),
        "samples": [{str(j): round(float(v), 5) for j, v in enumerate(row) if v} for row in x],
        "sample_types": [types[k] for k in y],
        "floors": floors,
    }
    correct = sum(confusion[t][t] for t in types)
    metrics = {
        "method": "cross_validation",
        "folds": int(fold.max()) + 1,
        "samples": len(samples),
        "correct": correct,
        "accuracy": correct / len(samples),
        "types": {
            t: {"samples": sum(confusion[t].values()), "correct": confusion[t][t], "predicted": dict(confusion[t])}
            for t in types
        },
    }
    return artifact, metrics


def predict(artifact: dict, text: str) -> Prediction | None:
    """None when the page has no text the classifier knows."""
    vocab = {g: i for i, g in enumerate(artifact["vocab"])}
    x = _vectors([_ngrams(text)], vocab, np.array(artifact["idf"]))[0]
    if not x.any():
        return None
    probabilities = _softmax((np.append(x, 1) @ np.array(artifact["weights"]))[None, :])[0]
    types = artifact["types"]
    best = int(probabilities.argmax())
    similar = max(
        sum(x[int(j)] * v for j, v in sample.items())
        for sample, t in zip(artifact["samples"], artifact["sample_types"], strict=True)
        if t == types[best]
    )
    return Prediction(
        type=types[best],
        confidence=float(probabilities[best]),
        known=bool(similar >= artifact["floors"][types[best]]),
        scores={t: float(p) for t, p in zip(types, probabilities, strict=True)},
    )
