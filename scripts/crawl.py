"""Download the NeurIPS 2026 dataset files from jalammar.github.io into ./data.

Usage: python scripts/crawl.py [out_dir]
"""
import sys
import urllib.request
from pathlib import Path

BASE = "https://jalammar.github.io/neurips_2026"
FILES = {
    "data/README.md": "README.md",
    "data/questions.jsonl": "questions.jsonl",
    "data/answers.jsonl": "answers.jsonl",
    "data/papers.jsonl": "papers.jsonl",
    "data/hierarchy.json": "hierarchy.json",
    "data/areas.json": "areas.json",
    "llms-full.txt": "llms-full.txt",
}


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "data")
    out.mkdir(parents=True, exist_ok=True)
    for remote, local in FILES.items():
        url = f"{BASE}/{remote}"
        print(f"GET {url}")
        with urllib.request.urlopen(url) as r:
            (out / local).write_bytes(r.read())


if __name__ == "__main__":
    main()
