"""End-to-end check: start the server over stdio and call every tool."""
import asyncio
import json
import os
import tempfile
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main() -> None:
    notes = os.path.join(tempfile.mkdtemp(), "notes.jsonl")
    params = StdioServerParameters(command=sys.executable, args=["-m", "neurips_2026_mcp.server"], env={**os.environ, "NEURIPS_2026_NOTES": notes, "NEURIPS_2026_OFFLINE": "1"})
    async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        tools = [t.name for t in (await s.list_tools()).tools]
        print("tools:", tools)

        async def call(tool, **kw):
            res = await s.call_tool(tool, kw)
            assert not res.is_error, res
            if res.structured_content is not None:
                sc = res.structured_content
                return sc["result"] if set(sc) == {"result"} else sc
            return json.loads(res.content[0].text)

        info = await call("dataset_info")
        assert info["papers"] == 9094 and info["questions"] == 882 and info["answers"] == 300, info
        r = await call("search_papers", query="speculative decoding draft model", limit=3)
        print("papers:", [(x["id"], x["title"][:60]) for x in r["results"]])
        assert r["results"]
        r2 = await call("search_papers", area="rag", limit=2)
        assert r2["total"] == 36, r2["total"]
        p = await call("get_paper", paper_id=r["results"][0]["id"].lstrip("p"))
        assert p["methodology"]
        q = await call("search_questions", query="time series forecasting non-stationary", answered_only=True, limit=3)
        print("questions:", [(x["id"], x["label"]) for x in q["results"]])
        qq = await call("get_question", question_id="0")
        a = await call("get_answer", question_id="0", sections=["bottom_line", "gaps"])
        print("answer:", a["bottom_line"][:150])
        cats = await call("list_categories", kind="question")
        areas = await call("list_areas")
        assert len(areas) == 26, len(areas)
        ar = await call("get_area", slug="reasoning")
        gp = await call("get_papers", paper_ids=qq["paper_ids"][:3])
        print("ok:", len(cats), "question cats;", len(ar["sub_categories"]), "reasoning subcats;", len(gp), "batched papers")

        # Conference networking tools and prompts.
        interests = ["LLM agent long-term memory", "reinforcement learning for LLM agents", "multi-agent collaboration"]
        fr = await call("find_researchers", interests=interests, limit=5)
        assert fr["researchers"] and fr["caveat"], fr
        top = fr["researchers"][0]
        print("top researcher:", top["name"], top["interests_covered"])
        prof = await call("get_researcher", name=top["name"].upper())
        assert prof["n_papers"] >= 1 and prof["papers"], prof
        miss = await call("get_researcher", name="No Such Person Xyz")
        assert "error" in miss
        pv = await call("prepare_poster_visit", paper_id="138880")
        assert pv["paper"]["methodology"] and pv["nearby_papers"], pv
        rc = await call("find_research_connections", interests=interests)
        assert rc["debates"] and rc["cross_field_bridges"], rc
        d = rc["debates"][0]
        assert d["side_a"]["papers"] and d["side_b"]["papers"], d
        note = await call("save_conversation_note", researcher=top["name"], note="Talked about memory write policies.", follow_up="send TRIM link")
        assert note["paper_ids"], note
        notes = await call("list_conversation_notes", researcher=top["name"])
        assert notes["notes"] and notes["notes"][-1]["papers"], notes
        prompts = [p.name for p in (await s.list_prompts()).prompts]
        assert {"networking_brief", "poster_questions", "research_connections", "conversation_followup", "poster_route"} <= set(prompts), prompts
        pr = await s.get_prompt("networking_brief", {"interests": "agent memory, RL"})
        assert "find_researchers" in pr.messages[0].content.text
        loc = await call("get_poster_locations", paper_ids=["138880", "p155719"])
        assert len(loc["posters"]) == 2 and loc["caveat"], loc  # offline here; schedule_test.py covers parsing
        print("networking ok:", len(fr["researchers"]), "researchers;", len(rc["debates"]), "debates;", prompts)


asyncio.run(main())
