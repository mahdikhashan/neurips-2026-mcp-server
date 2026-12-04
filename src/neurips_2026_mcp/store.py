"""Loads the NeurIPS 2026 dataset and provides lookup and BM25 keyword search."""
from __future__ import annotations

import json
import math
import os
import re
from collections import Counter, defaultdict
from functools import cached_property
from pathlib import Path

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = set(
    "a an and are as at be by can do does for from how in into is it its of on or that the "
    "their this to under via what when which while with without we our".split()
)


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP and len(t) > 1]


def _find_data_dir() -> Path:
    env = os.environ.get("NEURIPS_2026_DATA_DIR")
    candidates = [Path(env)] if env else []
    here = Path(__file__).resolve().parent
    candidates += [here / "data", here.parent.parent / "data"]
    for c in candidates:
        if (c / "papers.jsonl").exists():
            return c
    raise FileNotFoundError(
        "Dataset not found. Set NEURIPS_2026_DATA_DIR or run scripts/crawl.py. Tried: "
        + ", ".join(map(str, candidates))
    )


def _read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.tfs = [Counter(d) for d in docs]
        self.lens = [len(d) for d in docs]
        self.avg = sum(self.lens) / max(len(docs), 1)
        df: Counter = Counter()
        self.postings: dict[str, list[int]] = defaultdict(list)
        for i, tf in enumerate(self.tfs):
            for t in tf:
                df[t] += 1
                self.postings[t].append(i)
        n = len(docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def scores(self, query: str) -> dict[int, float]:
        out: dict[int, float] = defaultdict(float)
        for t in set(tokenize(query)):
            idf = self.idf.get(t)
            if idf is None:
                continue
            for i in self.postings[t]:
                f = self.tfs[i][t]
                denom = f + self.k1 * (1 - self.b + self.b * self.lens[i] / self.avg)
                out[i] += idf * f * (self.k1 + 1) / denom
        return out


class Store:
    def __init__(self, data_dir: Path | None = None):
        self.dir = data_dir or _find_data_dir()
        self.papers = _read_jsonl(self.dir / "papers.jsonl")
        self.questions = _read_jsonl(self.dir / "questions.jsonl")
        answers = _read_jsonl(self.dir / "answers.jsonl")
        self.hierarchy = json.loads((self.dir / "hierarchy.json").read_text(encoding="utf-8"))
        areas_path = self.dir / "areas.json"
        self.areas = json.loads(areas_path.read_text(encoding="utf-8")) if areas_path.exists() else []

        self.paper_by_id = {p["id"]: p for p in self.papers}
        self.question_by_id = {str(q["id"]): q for q in self.questions}
        self.answer_by_qid = {str(a["question_id"]): a for a in answers}
        self.area_by_slug = {a["slug"].removeprefix("area-"): a for a in self.areas}

        self.paper_areas: dict[str, list[str]] = defaultdict(list)
        for slug, area in self.area_by_slug.items():
            seen = set()
            for sc in area.get("sub_categories", []):
                for g in sc.get("groups", []):
                    for pid in g.get("paper_ids", []):
                        if pid not in seen:
                            seen.add(pid)
                            self.paper_areas[pid].append(slug)

    @cached_property
    def paper_index(self) -> BM25:
        def doc(p: dict) -> list[str]:
            title = p.get("title") or ""
            kw = " ".join(p.get("keywords") or [])
            body = " ".join(
                p.get(k) or ""
                for k in ("summary", "problem_statement", "methodology", "results", "contributions")
            )
            # Weight title and keywords more heavily by repetition.
            return tokenize(f"{title} {title} {title} {kw} {kw} {body}")

        return BM25([doc(p) for p in self.papers])

    @cached_property
    def question_index(self) -> BM25:
        def doc(q: dict) -> list[str]:
            label = q.get("label") or ""
            return tokenize(
                f"{label} {label} {q.get('question', '')} {q.get('group', '')} "
                f"{' '.join(q.get('approaches') or [])} {q.get('bottom_line') or ''}"
            )

        return BM25([doc(q) for q in self.questions])

    def resolve_paper_id(self, pid: str) -> str:
        pid = str(pid).strip()
        if pid.isdigit():
            pid = "p" + pid
        return pid
