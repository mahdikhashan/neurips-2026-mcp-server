# neurips-2026-mcp-server

An [MCP](https://modelcontextprotocol.io) server that lets any LLM agent search and read the
**NeurIPS 2026** dataset published at <https://jalammar.github.io/neurips_2026/>:

- **9,094 papers** with model-written summaries, methodology, results, keywords, categories and areas
- **882 research questions** the papers ask (clusters of papers working on the same problem)
- **300 checked answers** that synthesise what the papers found: agreed claims, disagreements, gaps

> All text in the dataset was written by language models from titles and abstracts and can be
> wrong. Abstracts are not included: follow `neurips_url` for the source.

## Tools

| Tool | What it does |
| --- | --- |
| `search_papers` | BM25 keyword search over papers, with filters: category, group, area, paper type, author |
| `get_paper` / `get_papers` | Full record for one paper, or brief records for many ids |
| `search_questions` | Keyword search over research questions (optionally answered only) |
| `get_question` | A question, its approaches, bottom line and paper ids |
| `get_answer` | The checked answer: convergence, contested, isolated, gaps, verification |
| `list_categories` | Paper (20) or question (12) categories, optionally with groups |
| `list_areas` / `get_area` | The 26 broad areas (reasoning, agents, rag, safety, ...) and their structure |
| `dataset_info` | Counts, version, source and caveats |

## Install

Requires [uv](https://docs.astral.sh/uv/). The data ships inside the package, so nothing else is downloaded.

### Claude Code

```bash
claude mcp add neurips-2026 -- uvx --from git+https://github.com/mahdikhashan/neurips-2026-mcp-server neurips-2026-mcp
```

### Claude Desktop, Cursor and other clients

```json
{
  "mcpServers": {
    "neurips-2026": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/mahdikhashan/neurips-2026-mcp-server", "neurips-2026-mcp"]
    }
  }
}
```

### As an HTTP server

```bash
uvx --from git+https://github.com/mahdikhashan/neurips-2026-mcp-server neurips-2026-mcp --transport streamable-http --host 0.0.0.0 --port 8000
```

Clients then connect to `http://<host>:8000/mcp`.

## Example prompts

- "What do NeurIPS 2026 papers say about KV cache compression? Cite paper ids."
- "Find the research question about reward hacking and summarise its checked answer and open gaps."
- "List benchmark papers in the agents area about web navigation."

## Data

The `data/` folder holds the files as published (version v0.1.0):

| File | Contents |
| --- | --- |
| `papers.jsonl` | One paper per line |
| `questions.jsonl` | One research question per line |
| `answers.jsonl` | One checked answer per line |
| `hierarchy.json` | Question and paper categories and groups |
| `areas.json` | The 26 areas, sub-categories, groups and paper ids |
| `llms-full.txt` | Every checked answer in one text file |
| `README.md` | Field reference from the source |

To refresh it from the source site:

```bash
python scripts/crawl.py
```

Set `NEURIPS_2026_DATA_DIR` to load the data from another folder.

## Development

```bash
uv venv && uv pip install -e .
.venv/bin/python tests/smoke_test.py
```

## Credits

The dataset was made by Jay Alammar: <https://jalammar.github.io/neurips_2026/>. Corrections to the
data go to the source site (`feedback/?on=<page>`), not to this repository. The source says no
licence has been set for the data files yet; check the source before reusing them.
