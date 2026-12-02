"""Dependency-free BM25 retriever over the markdown knowledge base.

Each KB file is split into paragraph-level chunks. BM25 is a deliberate first
choice: it is transparent, needs no embedding service, and is a strong baseline
for short FAQ-style documents. Swap in embeddings only if evals show it is the
bottleneck (see docs/decisions.md).
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = set(
    "a an the and or of to in on at for is are be can do does i my me you your we our it this "
    "with from by if as not any how what when where who which will was were have has".split()
)


def _stem(t: str) -> str:
    """Tiny plural stemmer (v2): wheelchairs -> wheelchair, refunds -> refund."""
    if len(t) > 4 and t.endswith("ies"):
        return t[:-3] + "y"
    if len(t) > 3 and t.endswith("s") and not t.endswith("ss"):
        return t[:-1]
    return t


def tokenize(text: str) -> list[str]:
    return [_stem(t) for t in _TOKEN.findall(text.lower()) if t not in _STOP]


@dataclass
class Chunk:
    doc_id: str
    title: str
    text: str


@dataclass
class Hit:
    chunk: Chunk
    score: float


class BM25Retriever:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75):
        self.chunks = chunks
        self.k1, self.b = k1, b
        # Title words are added to each chunk so short chunks still match the topic.
        self._docs = [tokenize(c.title + " " + c.text) for c in chunks]
        self._tf = [Counter(d) for d in self._docs]
        self._avgdl = sum(len(d) for d in self._docs) / max(len(self._docs), 1)
        df: Counter[str] = Counter()
        for d in self._docs:
            df.update(set(d))
        n = len(self._docs)
        self._idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    @classmethod
    def from_dir(cls, kb_dir: str | Path) -> "BM25Retriever":
        chunks: list[Chunk] = []
        for path in sorted(Path(kb_dir).glob("*.md")):
            raw = path.read_text(encoding="utf-8")
            lines = raw.strip().splitlines()
            title = lines[0].lstrip("# ").strip() if lines else path.stem
            body = "\n".join(lines[1:])
            for para in re.split(r"\n\s*\n", body):
                para = para.strip()
                if para:
                    chunks.append(Chunk(doc_id=path.stem, title=title, text=para))
        return cls(chunks)

    def search(self, query: str, k: int = 3) -> list[Hit]:
        q = tokenize(query)
        scored: list[Hit] = []
        for chunk, tf, doc in zip(self.chunks, self._tf, self._docs):
            dl = len(doc)
            s = 0.0
            for t in q:
                if t not in tf:
                    continue
                f = tf[t]
                s += self._idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self._avgdl))
            if s > 0:
                scored.append(Hit(chunk, s))
        scored.sort(key=lambda h: h.score, reverse=True)
        return scored[:k]
