"""MCP server exposing NeurIPS 2026 papers, research questions and checked answers."""
from __future__ import annotations

import argparse
from functools import lru_cache
from typing import Literal

from mcp.server.mcpserver import MCPServer

from . import networking, schedule
from .store import Store

mcp = MCPServer(
    "neurips-2026",
    version="0.3.0",
    instructions=(
        "Search and read NeurIPS 2026 papers (9,094), the research questions they ask (882), and "
        "checked answers for the 300 most-asked questions. Paper ids look like 'p156764' (NeurIPS "
        "poster number); question ids are integers as strings. Typical flow: search_questions or "
        "search_papers -> get_question / get_paper -> get_answer. For conferences: find_researchers, get_researcher, prepare_poster_visit, find_research_connections, get_poster_locations and conversation notes. All summaries and answers were "
        "written by language models from titles and abstracts and can be wrong; abstracts are not "
        "included, so point users to neurips_url for the source. Data: "
        "https://jalammar.github.io/neurips_2026/"
    ),
)


@lru_cache(maxsize=1)
def store() -> Store:
    return Store()


PAPER_BRIEF = ("id", "title", "authors", "category", "group", "paper_type", "keywords", "summary", "neurips_url")
PAPER_DETAIL_FIELDS = (
    "explain_to_a_5_year_old",
    "explain_to_a_5_year_old_longer",
    "explain_to_a_technical_audience",
    "problem_statement",
    "methodology",
    "results",
    "contributions",
    "limitations_assumptions",
    "practical_relevance",
)


def _brief_paper(p: dict, score: float | None = None) -> dict:
    out = {k: p.get(k) for k in PAPER_BRIEF}
    out["areas"] = store().paper_areas.get(p["id"], [])
    if score is not None:
        out["score"] = round(score, 3)
    return out


def _brief_question(q: dict, score: float | None = None) -> dict:
    out = {
        "id": str(q["id"]),
        "label": q.get("label"),
        "question": q.get("question"),
        "category": q.get("category"),
        "group": q.get("group"),
        "n_papers": q.get("n_papers"),
        "rank": q.get("rank"),
        "answered": q.get("answered"),
        "status": q.get("status"),
    }
    if score is not None:
        out["score"] = round(score, 3)
    return out


def _match(value: str | None, wanted: str | None) -> bool:
    return wanted is None or (value is not None and wanted.lower() in value.lower())


@mcp.tool()
def search_papers(
    query: str = "",
    category: str | None = None,
    group: str | None = None,
    area: str | None = None,
    paper_type: str | None = None,
    author: str | None = None,
    limit: int = 10,
    offset: int = 0,
) -> dict:
    """Keyword (BM25) search over NeurIPS 2026 papers: title, keywords, summary, problem, method, results.

    Args:
        query: Free-text keywords. Empty returns papers matching the filters only.
        category: Substring of the paper category name (see list_categories kind='paper').
        group: Substring of the paper group name.
        area: Area slug, e.g. 'reasoning', 'agents', 'rag', 'safety' (see list_areas).
        paper_type: e.g. 'method', 'benchmark_or_dataset', 'theory', 'analysis', 'survey_or_position'.
        author: Substring of an author name (case-insensitive).
        limit: Max results (1-50).
        offset: Skip this many results, for paging.
    """
    s = store()
    limit = max(1, min(limit, 50))
    area_ids = None
    if area:
        slug = area.removeprefix("area-")
        if slug not in s.area_by_slug:
            return {"error": f"Unknown area '{area}'.", "areas": sorted(s.area_by_slug)}
        area_ids = {pid for pid, slugs in s.paper_areas.items() if slug in slugs}

    def keep(p: dict) -> bool:
        if area_ids is not None and p["id"] not in area_ids:
            return False
        if paper_type and p.get("paper_type") != paper_type:
            return False
        if author and not any(author.lower() in (a or "").lower() for a in p.get("authors") or []):
            return False
        return _match(p.get("category"), category) and _match(p.get("group"), group)

    if query.strip():
        scored = sorted(s.paper_index.scores(query).items(), key=lambda kv: -kv[1])
        hits = [(s.papers[i], sc) for i, sc in scored if keep(s.papers[i])]
    else:
        hits = [(p, None) for p in s.papers if keep(p)]
    page = hits[offset : offset + limit]
    return {
        "total": len(hits),
        "offset": offset,
        "results": [_brief_paper(p, sc) for p, sc in page],
    }


@mcp.tool()
def get_paper(paper_id: str, detail: bool = True) -> dict:
    """Get one paper by id ('p156764' or the bare poster number '156764').

    Args:
        paper_id: Paper id.
        detail: Include the long model-written fields (methodology, results, explanations, ...).
    """
    s = store()
    p = s.paper_by_id.get(s.resolve_paper_id(paper_id))
    if not p:
        return {"error": f"No paper with id '{paper_id}'."}
    out = _brief_paper(p)
    out.update(
        openreview_id=p.get("openreview_id"),
        alphaxiv_url=p.get("alphaxiv_url"),
        question_ids=[str(q) for q in p.get("question_ids") or []],
    )
    if detail:
        out.update({k: p.get(k) for k in PAPER_DETAIL_FIELDS})
    return out


@mcp.tool()
def get_papers(paper_ids: list[str]) -> list[dict]:
    """Get brief records (title, authors, summary, url) for several papers at once, e.g. ids cited in an answer."""
    s = store()
    out = []
    for pid in paper_ids[:100]:
        p = s.paper_by_id.get(s.resolve_paper_id(pid))
        out.append(_brief_paper(p) if p else {"id": pid, "error": "not found"})
    return out


@mcp.tool()
def search_questions(
    query: str = "",
    category: str | None = None,
    answered_only: bool = False,
    limit: int = 10,
    offset: int = 0,
) -> dict:
    """Keyword search over the 882 research questions that NeurIPS 2026 papers ask.

    Questions are clusters of papers working on the same problem; the 300 largest have checked
    answers (answered=true) that synthesise what the papers found.

    Args:
        query: Free-text keywords. Empty lists questions by rank (most papers first).
        category: Substring of the question category name (see list_categories kind='question').
        answered_only: Only return questions that have a checked answer.
        limit: Max results (1-50).
        offset: Skip this many results.
    """
    s = store()
    limit = max(1, min(limit, 50))

    def keep(q: dict) -> bool:
        return _match(q.get("category"), category) and (not answered_only or bool(q.get("answered")))

    if query.strip():
        scored = sorted(s.question_index.scores(query).items(), key=lambda kv: -kv[1])
        hits = [(s.questions[i], sc) for i, sc in scored if keep(s.questions[i])]
    else:
        hits = [(q, None) for q in sorted(s.questions, key=lambda q: q.get("rank") or 1e9) if keep(q)]
    page = hits[offset : offset + limit]
    return {"total": len(hits), "offset": offset, "results": [_brief_question(q, sc) for q, sc in page]}


@mcp.tool()
def get_question(question_id: str, include_papers: bool = False) -> dict:
    """Get a research question: text, category, approaches, short bottom line and the ids of its papers.

    Args:
        question_id: Question id, e.g. '0'.
        include_papers: Also return brief records for each paper (can be long).
    """
    s = store()
    q = s.question_by_id.get(str(question_id).strip())
    if not q:
        return {"error": f"No question with id '{question_id}'."}
    out = _brief_question(q)
    out.update(
        approaches=q.get("approaches"),
        bottom_line=q.get("bottom_line"),
        paper_ids=q.get("paper_ids"),
        has_answer=str(q["id"]) in s.answer_by_qid,
    )
    if include_papers:
        out["papers"] = [_brief_paper(s.paper_by_id[p]) for p in q.get("paper_ids") or [] if p in s.paper_by_id]
    return out


AnswerSection = Literal[
    "bottom_line", "convergence", "contested", "isolated", "gaps", "off_topic", "not_placed", "verification"
]


@mcp.tool()
def get_answer(
    question_id: str,
    sections: list[AnswerSection] | None = None,
) -> dict:
    """Get the checked answer for a research question (available for the 300 most-asked).

    The answer synthesises the papers: 'convergence' lists claims several papers support (with
    evidence per paper id), 'contested' lists disagreements, 'isolated' single-paper claims, 'gaps'
    what no paper covers, and 'verification' what the two checking models changed or disputed.

    Args:
        question_id: Question id.
        sections: Which parts to return. Default: bottom_line, convergence, contested, isolated, gaps.
    """
    s = store()
    qid = str(question_id).strip()
    a = s.answer_by_qid.get(qid)
    if not a:
        q = s.question_by_id.get(qid)
        msg = "No question with that id." if not q else "This question has no checked answer (only the top 300 do)."
        return {"error": msg, "question_id": qid}
    ans = a.get("answer") or {}
    wanted = sections or ["bottom_line", "convergence", "contested", "isolated", "gaps"]
    out = {"question_id": qid, "status": a.get("status")}
    q = s.question_by_id.get(qid)
    if q:
        out["question"] = q.get("question")
    for k in wanted:
        out[k] = ans.get(k)
    return out


@mcp.tool()
def list_categories(kind: Literal["paper", "question"] = "paper", include_groups: bool = False) -> list[dict]:
    """List paper categories (20) or question categories (12), with counts and optionally their groups."""
    s = store()
    h = s.hierarchy
    cats = h["paper_categories" if kind == "paper" else "question_categories"]
    groups = h["paper_groups" if kind == "paper" else "question_groups"]
    items = s.papers if kind == "paper" else s.questions
    counts = {}
    for it in items:
        counts[it.get("category_id")] = counts.get(it.get("category_id"), 0) + 1
    out = []
    for c in cats:
        row = {
            "id": c["id"],
            "name": c["name"],
            "description": c.get("desc") or c.get("line"),
            "count": counts.get(c["id"], 0),
        }
        if include_groups:
            row["groups"] = [{"id": g["id"], "name": g["name"]} for g in groups if g.get("cat") == c["id"]]
        out.append(row)
    return out


@mcp.tool()
def list_areas() -> list[dict]:
    """List the 26 broad research areas (e.g. reasoning, agents, rag, safety) with paper counts."""
    return [
        {"slug": slug, "name": a["name"], "parent": a.get("parent"), "n_papers": a.get("n_papers")}
        for slug, a in store().area_by_slug.items()
    ]


@mcp.tool()
def get_area(slug: str, include_paper_ids: bool = False) -> dict:
    """Get an area's sub-categories and groups (with descriptions), optionally with their paper ids."""
    s = store()
    a = s.area_by_slug.get(slug.removeprefix("area-"))
    if not a:
        return {"error": f"Unknown area '{slug}'.", "areas": sorted(s.area_by_slug)}
    subs = []
    for sc in a.get("sub_categories", []):
        groups = []
        for g in sc.get("groups", []):
            row = {"id": g["id"], "name": g["name"], "description": g.get("description"), "n_papers": len(g.get("paper_ids", []))}
            if include_paper_ids:
                row["paper_ids"] = g.get("paper_ids", [])
            groups.append(row)
        subs.append({"id": sc["id"], "name": sc["name"], "description": sc.get("description"), "groups": groups})
    return {
        "slug": slug.removeprefix("area-"),
        "name": a["name"],
        "parent": a.get("parent"),
        "n_papers": a.get("n_papers"),
        "how_picked": a.get("how_picked"),
        "sub_categories": subs,
    }


@mcp.tool()
def dataset_info() -> dict:
    """Describe the dataset: counts, version, provenance and caveats."""
    s = store()
    return {
        "name": "NeurIPS 2026: what the papers ask, and the papers themselves",
        "version": "v0.1.0",
        "source": "https://jalammar.github.io/neurips_2026/",
        "papers": len(s.papers),
        "questions": len(s.questions),
        "answers": len(s.answer_by_qid),
        "areas": len(s.areas),
        "caveat": "All text was written by language models from titles and abstracts and can be wrong.",
        "corrections": "https://jalammar.github.io/neurips_2026/feedback/?on=site",
    }


# --- Conference networking -------------------------------------------------------------


@mcp.tool()
def find_researchers(
    interests: list[str],
    area: str | None = None,
    limit: int = 15,
    papers_per_interest: int = 80,
    min_interests: int = 1,
) -> dict:
    """Rank NeurIPS 2026 authors whose papers match your research interests: who to meet.

    Searches each interest separately, then scores every author by how relevant their papers are,
    counting sole/first/last authorship fully and middle authorship at half, and favouring people
    who cover several of your interests. Names are not disambiguated and authorship does not mean
    the person attends in person.

    Args:
        interests: Your research interests, one per item, e.g. ["agent memory", "reinforcement learning for LLM agents"].
        area: Optional area slug to restrict papers (see list_areas).
        limit: Number of researchers to return (1-50).
        papers_per_interest: How many top papers to consider for each interest (10-300).
        min_interests: Only return researchers covering at least this many of your interests.
    """
    return networking.find_researchers(store(), interests, area, limit, papers_per_interest, min_interests)


@mcp.tool()
def get_researcher(name: str) -> dict:
    """Research profile of one author: their NeurIPS 2026 papers, role on each, frequent co-authors,
    groups, areas and the research questions their papers address. Matches the name exactly
    (case-insensitive); if nothing matches, returns similar names."""
    return networking.get_researcher(store(), name)


@mcp.tool()
def prepare_poster_visit(paper_id: str) -> dict:
    """Everything needed to prepare good questions before visiting a poster: the paper's problem,
    method, results and limitations; where it stands in the debates of its research questions;
    gaps in the field; and nearby papers to compare it with."""
    return networking.prepare_poster_visit(store(), paper_id)


@mcp.tool()
def find_research_connections(interests: list[str], questions_per_interest: int = 4, limit: int = 12) -> dict:
    """Find conversations worth having: researchers who reached different conclusions on the same
    research question (from checked answers), and papers from other fields that sit close to your
    topic on the paper map.

    Args:
        interests: Your research interests, one per item.
        questions_per_interest: Answered research questions to scan for each interest.
        limit: Max number of debates to return.
    """
    return networking.find_research_connections(store(), interests, questions_per_interest, limit)


@mcp.tool()
def get_poster_locations(paper_ids: list[str]) -> dict:
    """Where and when each poster is presented: session date and time, hall and board number.

    Reads the official NeurIPS 2026 poster page for each paper live (the dataset has no
    schedule), then returns the posters sorted into a day-by-day route. Up to 40 ids.

    Args:
        paper_ids: Paper ids ('p138880' or '138880').
    """
    return schedule.poster_locations(store(), paper_ids)


@mcp.prompt()
def poster_route(paper_ids: str) -> str:
    """Plan a day-by-day route through the posters you want to see."""
    return (
        f"Call get_poster_locations for these papers: {paper_ids}. Then give me a day-by-day plan: for "
        "each session, the posters in order of hall and board number, with one line on why each is worth "
        "the visit. Flag sessions where two of my posters clash, and list posters with no session yet. "
        "Remind me to check the official schedule for changes."
    )


@mcp.tool()
def save_conversation_note(researcher: str, note: str, paper_ids: list[str] | None = None, follow_up: str | None = None) -> dict:
    """Save a note after talking to someone at the conference. The note is linked to the
    researcher's papers and stored locally (NEURIPS_2026_NOTES, default ~/.neurips-2026-mcp/notes.jsonl).

    Args:
        researcher: Who you talked to.
        note: What you discussed.
        paper_ids: Papers you talked about; defaults to all of this researcher's papers.
        follow_up: Optional next step, e.g. "send dataset link".
    """
    return networking.save_conversation_note(store(), researcher, note, paper_ids, follow_up)


@mcp.tool()
def list_conversation_notes(researcher: str | None = None) -> dict:
    """List saved conversation notes, optionally for one researcher, with the linked papers."""
    return networking.list_conversation_notes(store(), researcher)


@mcp.prompt()
def networking_brief(interests: str) -> str:
    """Who should I meet at NeurIPS 2026? A personalised networking brief."""
    return (
        f"Act as my NeurIPS 2026 networking agent. My research interests are: {interests}.\n\n"
        "1. Call find_researchers with my interests (one per item), then get_researcher for the most promising names.\n"
        "2. Call find_research_connections with the same interests.\n"
        "3. For the top papers, call prepare_poster_visit.\n\n"
        "Then write:\n"
        "A. My top 10 researchers to talk to. For each: name, relevant paper titles and ids, main contribution, "
        "why it matters for my interests, one specific technical question, one possible collaboration, and a short conversation opener.\n"
        "B. Five research conversations worth having, using the debates from find_research_connections.\n"
        "C. Three connections to other fields I might overlook, using the cross-field bridges.\n"
        "D. Five technical questions likely to start a real discussion.\n"
        "E. A one-page preparation brief to read before the conference.\n\n"
        "Rules: give the evidence (paper ids) for every recommendation. Do not assume any author is attending; "
        "say attendance, schedules and contact details must be checked separately. Do not invent contact details "
        "or session times. Prefer relevant work over famous names."
    )


@mcp.prompt()
def poster_questions(paper_id: str) -> str:
    """Three sharp questions to ask at a poster."""
    return (
        f"Call prepare_poster_visit for paper {paper_id}. Then give me three questions to ask the authors: "
        "one about the method, one about a limitation or assumption, and one about future work. Ground each "
        "question in a specific field of the record, and use the research-question debates to ask where the "
        "paper stands. Add one sentence on how this paper differs from its nearest neighbour."
    )


@mcp.prompt()
def research_connections(interests: str) -> str:
    """Pairs of researchers who disagree, and links to other fields."""
    return (
        f"Call find_research_connections with these interests: {interests}. For each debate, name the "
        "researchers on both sides, state the disagreement in one sentence, and suggest a question that "
        "would interest both. Then explain each cross-field bridge and what idea could transfer."
    )


@mcp.prompt()
def conversation_followup(researcher: str) -> str:
    """Turn notes from a conversation into follow-up ideas."""
    return (
        f"Call list_conversation_notes for {researcher} and get_researcher for the same name. Summarise "
        "what we discussed, link it to their papers, and propose two concrete follow-ups: one message I "
        "could send and one small joint experiment or idea."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transport", choices=["stdio", "sse", "streamable-http"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    store()  # load data up front so the first tool call is fast
    if args.transport == "stdio":
        mcp.run()
    else:
        mcp.run(transport=args.transport, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
