"""Classify popup text by vector search over labelled examples.

Texts are embedded as TF-IDF vectors (word + character n-grams, so short
and slightly reworded popups still match). A new popup is classified by its
k nearest labelled neighbours by cosine similarity, weighted by score.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

import numpy as np
from scipy.sparse import hstack
from sklearn.feature_extraction.text import TfidfVectorizer

from .examples import LABELLED_POPUPS


@dataclass
class Match:
    text: str
    label: str
    score: float


class PopupIndex:
    def __init__(self, examples: list[tuple[str, str]] | None = None, k: int = 3):
        self.examples = list(examples or LABELLED_POPUPS)
        if not self.examples:
            raise ValueError("need at least one labelled example")
        self.k = k
        texts = [t for t, _ in self.examples]
        self.word = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english")
        self.char = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        self.matrix = self._embed(texts, fit=True)

    def _embed(self, texts: list[str], fit: bool = False):
        if fit:
            m = hstack([self.word.fit_transform(texts), self.char.fit_transform(texts)])
        else:
            m = hstack([self.word.transform(texts), self.char.transform(texts)])
        m = m.tocsr()
        norms = np.sqrt(m.multiply(m).sum(axis=1)).A1
        norms[norms == 0] = 1.0
        return m.multiply(1 / norms[:, None]).tocsr()

    def search(self, text: str, top_k: int = 5) -> list[Match]:
        q = self._embed([text])
        scores = (self.matrix @ q.T).toarray().ravel()
        order = np.argsort(-scores)[:top_k]
        return [Match(self.examples[i][0], self.examples[i][1], float(scores[i])) for i in order]

    def classify(self, text: str) -> tuple[str, float]:
        if not text.strip():
            return "unknown", 0.0
        votes: dict[str, float] = defaultdict(float)
        matches = self.search(text, self.k)
        for m in matches:
            votes[m.label] += m.score
        label, score = max(votes.items(), key=lambda kv: kv[1])
        total = sum(votes.values()) or 1.0
        if matches[0].score < 0.05:
            return "unknown", 0.0
        return label, round(score / total, 3)


def leave_one_out_accuracy(examples: list[tuple[str, str]] | None = None, k: int = 3) -> float:
    """Hold each example out, rebuild the index on the rest, and classify it."""
    examples = list(examples or LABELLED_POPUPS)
    correct = 0
    for i, (text, label) in enumerate(examples):
        index = PopupIndex(examples[:i] + examples[i + 1 :], k=k)
        if index.classify(text)[0] == label:
            correct += 1
    return correct / len(examples)
