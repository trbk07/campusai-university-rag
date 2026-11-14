"""A dependency-light BM25 index persisted as JSON."""

from __future__ import annotations

import json
import math
from sys import intern
from collections import Counter
from dataclasses import dataclass
from typing import Iterable
from pathlib import Path

from .tokenizer_vi import normalized_tokens, retrieval_text


@dataclass(frozen=True)
class BM25Statistics:
    """Shared scoring scale for exactly the selected document indexes."""

    count: int
    average_length: float
    document_frequency: Counter

    @classmethod
    def from_indexes(cls, indexes: Iterable[BM25Index]) -> BM25Statistics:
        count = total_length = 0
        frequencies = Counter()
        for index in indexes:
            count += len(index.items)
            total_length += index.total_length
            frequencies.update(index.document_frequency)
        return cls(count, total_length / max(1, count), frequencies)


class BM25Index:
    """BM25Okapi-style index over chunks from exactly one document."""

    def __init__(self, items: list[dict] | None = None, language: str | None = None) -> None:
        self.language = language
        self.items: list[dict] = []
        self.tokens: list[list[str]] = []
        self.term_frequency: list[Counter] = []
        self.document_frequency: Counter = Counter()
        self.avgdl = 0.0
        self.total_length = 0
        if items:
            self.build(items)

    def build(self, items: list[dict]) -> None:
        self.items = items
        # Tokens are immutable. Reuse equal strings across chunks/documents
        # instead of retaining a new Unicode allocation for every occurrence.
        self.tokens = [[intern(token) for token in normalized_tokens(retrieval_text(item), self.language)]
                       for item in items]
        self.term_frequency = [Counter(tokens) for tokens in self.tokens]
        self.document_frequency = Counter()
        for tokens in self.tokens:
            self.document_frequency.update(set(tokens))
        self.total_length = sum(map(len, self.tokens))
        self.avgdl = self.total_length / max(1, len(self.tokens))

    def search(self, query: str, top_k: int = 10,
               eligible_ids: set[str] | None = None, *,
               statistics: BM25Statistics | None = None) -> list[tuple[str, float]]:
        query_tokens = normalized_tokens(query, self.language)
        n = statistics.count if statistics is not None else len(self.items)
        avgdl = statistics.average_length if statistics is not None else self.avgdl
        document_frequency = (statistics.document_frequency if statistics is not None
                              else self.document_frequency)
        if not n or not self.items:
            return []
        k1, b = 1.5, 0.75
        query_terms = [(term, math.log(1.0 + (n - document_frequency.get(term, 0) + 0.5)
                       / (document_frequency.get(term, 0) + 0.5))) for term in query_tokens]
        scored = []
        for index, frequencies in enumerate(self.term_frequency):
            if eligible_ids is not None and self.items[index]["chunk_id"] not in eligible_ids:
                continue
            length = len(self.tokens[index]) or 1
            length_norm = k1 * (1 - b + b * length / max(avgdl, 1e-9))
            score = 0.0
            for term, idf in query_terms:
                if not frequencies.get(term):
                    continue
                tf = frequencies[term]
                norm = tf + length_norm
                score += idf * (tf * (k1 + 1)) / norm
            if score > 0:
                scored.append((self.items[index]["chunk_id"], score))
        return sorted(scored, key=lambda pair: (-pair[1], pair[0]))[:top_k]

    def to_dict(self) -> dict:
        return {"language": self.language, "items": self.items}

    def save(self, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.to_dict(), ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "BM25Index":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(data["items"], data.get("language"))
