"""Conference networking helpers: rank researchers, profile them, prepare poster visits,
find research connections, and keep notes from conversations.

Everything here is derived from the paper records. Author names are not disambiguated, and
being an author says nothing about attending the conference.
"""
from __future__ import annotations

import json
import math
import os
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .store import Store

CAVEAT = (
    "Derived from paper author lists only. Names are not disambiguated (two people can share a "
    "name), and authorship does not mean the person is attending NeurIPS 2026 in person. Check "
    "attendance, poster sessions and contact details independently."
)

_WS = re.compile(r"\s+")


def norm_name(name: str) -> str:
    return _WS.sub(" ", (name or "").strip()).casefold()


def _role(authors: list[str], name_key: str) -> str:
    keys = [norm_name(a) for a in authors]
    if len(keys) == 1:
        return "sole"
    if keys[0] == name_key:
        return "first"
    if keys[-1] == name_key:
        return "last"
    return "middle"


_ROLE_WEIGHT = {"sole": 1.0, "first": 1.0, "last": 1.0, "middle": 0.5}


def _paper_row(p: dict, **extra) -> dict:
    row = {
        "id": p["id"],
        "title": p.get("title"),
        "n_authors": len(p.get("authors") or []),
        "group": p.get("group"),
        "paper_type": p.get("paper_type"),
        "neurips_url": p.get("neurips_url"),
    }
    row.update(extra)
    return row


def _relevant_papers(s: Store, interests: list[str], per_interest: int, area: str | None) -> dict[int, dict]:
    """Paper index -> {'rel': summed normalised BM25 score, 'interests': [...]}."""
    allowed = None
    if area:
        slug = area.removeprefix("area-")
        allowed = {pid for pid, slugs in s.paper_areas.items() if slug in slugs}
    hits: dict[int, dict] = {}
    for interest in interests:
        scored = sorted(s.paper_index.scores(interest).items(), key=lambda kv: -kv[1])
        if allowed is not None:
            scored = [(i, sc) for i, sc in scored if s.papers[i]["id"] in allowed]
        scored = scored[:per_interest]
        if not scored:
            continue
        top = scored[0][1]
        for i, sc in scored:
            h = hits.setdefault(i, {"rel": 0.0, "interests": []})
            h["rel"] += sc / top
            h["interests"].append(interest)
    return hits


def find_researchers(
    s: Store,
    interests: list[str],
    area: str | None = None,
    limit: int = 15,
    papers_per_interest: int = 80,
    min_interests: int = 1,
) -> dict:
    interests = [i.strip() for i in interests if i and i.strip()]
    if not interests:
        return {"error": "Give at least one research interest."}
    hits = _relevant_papers(s, interests, max(10, min(papers_per_interest, 300)), area)

    agg: dict[str, dict] = {}
    for i, h in hits.items():
        p = s.papers[i]
        authors = p.get("authors") or []
        for a in authors:
            key = norm_name(a)
            if not key:
                continue
            role = _role(authors, key)
            r = agg.setdefault(key, {"name": a, "score": 0.0, "papers": [], "interests": set(), "roles": Counter(), "groups": Counter()})
            r["score"] += h["rel"] * _ROLE_WEIGHT[role]
            r["interests"].update(h["interests"])
            r["roles"][role] += 1
            if p.get("group"):
                r["groups"][p["group"]] += 1
            r["papers"].append(_paper_row(p, role=role, relevance=round(h["rel"], 3), matched_interests=sorted(set(h["interests"]))))

    rows = [r for r in agg.values() if len(r["interests"]) >= min_interests]
    # Breadth across the user's interests matters more than volume: scale by coverage.
    for r in rows:
        r["rank_score"] = r["score"] * (1 + len(r["interests"])) / (1 + len(interests))
    rows.sort(key=lambda r: -r["rank_score"])
    out = []
    for r in rows[: max(1, min(limit, 50))]:
        r["papers"].sort(key=lambda x: -x["relevance"])
        out.append({
            "name": r["name"],
            "score": round(r["rank_score"], 3),
            "n_relevant_papers": len(r["papers"]),
            "interests_covered": sorted(r["interests"]),
            "roles": dict(r["roles"]),
            "main_groups": [g for g, _ in r["groups"].most_common(3)],
            "papers": r["papers"][:6],
        })
    return {
        "interests": interests,
        "papers_considered": len(hits),
        "researchers_considered": len(rows),
        "ranking": "Sum over relevant papers of normalised BM25 relevance, weighted 1.0 for sole/first/last author and 0.5 for middle author, scaled by how many of your interests the researcher covers.",
        "caveat": CAVEAT,
        "researchers": out,
    }


def get_researcher(s: Store, name: str) -> dict:
    key = norm_name(name)
    papers = [p for p in s.papers if any(norm_name(a) == key for a in p.get("authors") or [])]
    if not papers:
        close = sorted({a for p in s.papers for a in p.get("authors") or [] if key and key in norm_name(a)})[:20]
        return {"error": f"No author named exactly '{name}'.", "similar_names": close}
    coauthors: Counter = Counter()
    groups: Counter = Counter()
    areas: Counter = Counter()
    qids: Counter = Counter()
    rows = []
    for p in papers:
        authors = p.get("authors") or []
        for a in authors:
            if norm_name(a) != key:
                coauthors[a] += 1
        if p.get("group"):
            groups[p["group"]] += 1
        for a in s.paper_areas.get(p["id"], []):
            areas[a] += 1
        for q in p.get("question_ids") or []:
            qids[str(q)] += 1
        rows.append(_paper_row(p, role=_role(authors, key), summary=p.get("summary"), keywords=p.get("keywords"),
                               question_ids=[str(q) for q in p.get("question_ids") or []]))
    questions = []
    for qid, n in qids.most_common(8):
        q = s.question_by_id.get(qid)
        if q:
            questions.append({"id": qid, "label": q.get("label"), "n_papers": q.get("n_papers"), "answered": q.get("answered"), "papers_by_this_author": n})
    return {
        "name": papers[0]["authors"][[norm_name(a) for a in papers[0]["authors"]].index(key)],
        "n_papers": len(papers),
        "papers": rows,
        "frequent_coauthors": [{"name": a, "shared_papers": n} for a, n in coauthors.most_common(10)],
        "groups": [g for g, _ in groups.most_common(5)],
        "areas": [a for a, _ in areas.most_common(5)],
        "research_questions": questions,
        "caveat": CAVEAT,
    }


def _mentions(answer: dict, pid: str) -> dict:
    """Where a paper id appears in a checked answer."""
    found = {"convergence": [], "contested": [], "isolated": []}
    for c in answer.get("convergence") or []:
        ids = [x.get("paper") for x in c.get("supports") or []] + [x.get("paper") for x in c.get("qualifies") or []]
        if pid in ids:
            found["convergence"].append(c.get("claim"))
    for c in answer.get("contested") or []:
        for side in ("side_a", "side_b"):
            if pid in (c.get(side) or {}).get("papers", []):
                other = "side_b" if side == "side_a" else "side_a"
                found["contested"].append({
                    "topic": c.get("topic"),
                    "this_paper_position": c[side].get("position"),
                    "other_position": (c.get(other) or {}).get("position"),
                    "other_papers": (c.get(other) or {}).get("papers", []),
                    "why_they_differ": c.get("why_they_differ"),
                })
    for c in answer.get("isolated") or []:
        if pid in [x.get("paper") for x in c.get("papers") or []]:
            found["isolated"].append(c.get("claim"))
    return {k: v for k, v in found.items() if v}


def _nearest(s: Store, p: dict, k: int, other_category: bool = False) -> list[dict]:
    if p.get("map_x") is None:
        return []
    x, y = p["map_x"], p["map_y"]
    cands = []
    for q in s.papers:
        if q["id"] == p["id"] or q.get("map_x") is None:
            continue
        if other_category and q.get("category_id") == p.get("category_id"):
            continue
        cands.append((math.hypot(q["map_x"] - x, q["map_y"] - y), q))
    cands.sort(key=lambda t: t[0])
    return [_paper_row(q, authors=q.get("authors"), category=q.get("category"), map_distance=round(d, 3)) for d, q in cands[:k]]


def prepare_poster_visit(s: Store, paper_id: str) -> dict:
    p = s.paper_by_id.get(s.resolve_paper_id(paper_id))
    if not p:
        return {"error": f"No paper with id '{paper_id}'."}
    debates = []
    for qid in p.get("question_ids") or []:
        qid = str(qid)
        q = s.question_by_id.get(qid)
        if not q:
            continue
        row = {"question_id": qid, "label": q.get("label"), "question": q.get("question"), "approaches": q.get("approaches")}
        a = s.answer_by_qid.get(qid)
        if a:
            ans = a.get("answer") or {}
            row["where_this_paper_appears"] = _mentions(ans, p["id"])
            row["field_gaps"] = ans.get("gaps")
        debates.append(row)
    return {
        "paper": {
            "id": p["id"], "title": p.get("title"), "authors": p.get("authors"), "neurips_url": p.get("neurips_url"),
            "openreview_id": p.get("openreview_id"), "group": p.get("group"), "paper_type": p.get("paper_type"),
            "problem_statement": p.get("problem_statement"), "methodology": p.get("methodology"),
            "results": p.get("results"), "contributions": p.get("contributions"),
            "limitations_assumptions": p.get("limitations_assumptions"),
        },
        "research_questions": debates,
        "nearby_papers": _nearest(s, p, 5),
        "how_to_use": "Write three questions: one on the method, one on a limitation or assumption, one on future work. Ground each in a field above, and use the debates and field gaps to ask where this paper stands.",
        "caveat": "Fields were written by a language model from the title and abstract. Read the paper before quoting it to the authors.",
    }


def find_research_connections(s: Store, interests: list[str], questions_per_interest: int = 4, limit: int = 12) -> dict:
    interests = [i.strip() for i in interests if i and i.strip()]
    if not interests:
        return {"error": "Give at least one research interest."}

    def people(pids: list[str]) -> list[dict]:
        return [{"id": pid, "title": s.paper_by_id[pid].get("title"), "authors": s.paper_by_id[pid].get("authors")}
                for pid in pids if pid in s.paper_by_id]

    seen_q: set[str] = set()
    debates = []
    for interest in interests:
        scored = sorted(s.question_index.scores(interest).items(), key=lambda kv: -kv[1])
        taken = 0
        for i, _ in scored:
            q = s.questions[i]
            qid = str(q["id"])
            if qid not in s.answer_by_qid:
                continue
            taken += 1
            if taken > questions_per_interest:
                break
            if qid in seen_q:
                continue
            seen_q.add(qid)
            for c in (s.answer_by_qid[qid].get("answer") or {}).get("contested") or []:
                debates.append({
                    "interest": interest, "question_id": qid, "question": q.get("label"), "topic": c.get("topic"),
                    "kind": c.get("kind"),
                    "side_a": {"position": (c.get("side_a") or {}).get("position"), "papers": people((c.get("side_a") or {}).get("papers", []))},
                    "side_b": {"position": (c.get("side_b") or {}).get("position"), "papers": people((c.get("side_b") or {}).get("papers", []))},
                    "why_they_differ": c.get("why_they_differ"),
                })

    # Cross-field bridges: for the most relevant papers, the nearest paper on the map in another category.
    hits = _relevant_papers(s, interests, 40, None)
    top = sorted(hits.items(), key=lambda kv: -kv[1]["rel"])[:6]
    bridges = []
    for i, h in top:
        p = s.papers[i]
        near = _nearest(s, p, 1, other_category=True)
        if near:
            bridges.append({"your_area_paper": _paper_row(p, authors=p.get("authors"), category=p.get("category")),
                            "nearby_in_other_field": near[0]})
    return {
        "interests": interests,
        "debates": debates[: max(1, min(limit, 50))],
        "cross_field_bridges": bridges,
        "how_to_use": "Debates pair researchers who reached different conclusions on the same question: a good opening for a conversation with either side. Bridges are papers close on the topic map but filed under another category.",
        "caveat": CAVEAT,
    }


def _notes_path() -> Path:
    env = os.environ.get("NEURIPS_2026_NOTES")
    return Path(env) if env else Path.home() / ".neurips-2026-mcp" / "notes.jsonl"


def save_conversation_note(s: Store, researcher: str, note: str, paper_ids: list[str] | None = None, follow_up: str | None = None) -> dict:
    if not researcher.strip() or not note.strip():
        return {"error": "Give a researcher name and a note."}
    pids = [s.resolve_paper_id(p) for p in paper_ids or []]
    if not pids:
        key = norm_name(researcher)
        pids = [p["id"] for p in s.papers if any(norm_name(a) == key for a in p.get("authors") or [])]
    entry = {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "researcher": researcher.strip(),
        "note": note.strip(),
        "follow_up": (follow_up or "").strip() or None,
        "paper_ids": [p for p in pids if p in s.paper_by_id],
    }
    path = _notes_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    entry["saved_to"] = str(path)
    return entry


def list_conversation_notes(s: Store, researcher: str | None = None) -> dict:
    path = _notes_path()
    if not path.exists():
        return {"notes": [], "saved_to": str(path)}
    with path.open(encoding="utf-8") as f:
        notes = [json.loads(line) for line in f if line.strip()]
    if researcher:
        key = norm_name(researcher)
        notes = [n for n in notes if key in norm_name(n.get("researcher", ""))]
    for n in notes:
        n["papers"] = [{"id": pid, "title": s.paper_by_id[pid].get("title")} for pid in n.get("paper_ids", []) if pid in s.paper_by_id]
    return {"notes": notes, "saved_to": str(path)}
