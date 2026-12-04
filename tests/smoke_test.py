"""End-to-end check: start the server over stdio and call every tool."""
import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["-m", "neurips_2026_mcp.server"])
    async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        tools = [t.name for t in (await s.list_tools()).tools]
        print("tools:", tools)

        async def call(name, **kw):
            res = await s.call_tool(name, kw)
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


asyncio.run(main())
