# neurips-2026-mcp-server

![NeurIPS 2026 MCP server](assets/header.png)

An [MCP](https://modelcontextprotocol.io) server that lets any LLM agent search and read the
**NeurIPS 2026** dataset published at <https://jalammar.github.io/neurips_2026/>:

- **9,094 papers** with model-written summaries, methodology, results, keywords, categories and areas
- **882 research questions** the papers ask (clusters of papers working on the same problem)
- **300 checked answers** that synthesise what the papers found: agreed claims, disagreements, gaps

> All text in the dataset was written by language models from titles and abstracts and can be
> wrong. Abstracts are not included: follow `neurips_url` for the source.

## Features

**Research**
- **Search** 9,094 papers by keyword, with filters for category, group, area, paper type and author.
- **Read the debates.** For each of the 300 most-asked research questions, see what the papers agree on, where they disagree, single-paper claims and what nobody has tested.
- **Find related work** for a paper or an idea, across application, method, dataset, training pipeline and model size.
- **Follow a paper to its reviews.** Many records carry an `openreview_id`.

**At the conference**
- **Who should I meet?** `find_researchers` ranks authors whose papers match your interests. It weights sole, first and last authors more, and favours people who cover several of your interests.
- **Researcher profiles.** `get_researcher` lists someone's NeurIPS 2026 papers, their role on each, frequent co-authors and the research questions they work on.
- **Poster prep.** `prepare_poster_visit` gathers a paper's method, results and limitations, where it stands in its field's debates, and nearby papers, so you can ask sharp questions.
- **Research connections.** `find_research_connections` finds researchers who reached different conclusions on the same question, and papers from other fields that sit close to your topic.
- **Poster locations.** `get_poster_locations` reads each poster's session time, hall and board number from the official NeurIPS 2026 page and sorts your posters into a day-by-day route.
- **Conversation notes.** `save_conversation_note` and `list_conversation_notes` keep notes from your conversations, linked to the person's papers. Notes are stored only on your machine.

> `get_poster_locations` is the only tool that uses the network: it reads public poster pages on
> neurips.cc and caches them for an hour. Set `NEURIPS_2026_OFFLINE=1` to turn this off.
>
> The networking tools work from author lists. Names are not disambiguated, and being an author
> does not mean someone is attending in person. The dataset has no attendance or contact
> information: check those yourself.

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
| `find_researchers` | Rank authors by how well their papers match a list of interests |
| `get_researcher` | One author's papers, roles, co-authors, groups and research questions |
| `prepare_poster_visit` | A paper's method, results, limitations, debates and nearest papers |
| `find_research_connections` | Debates between researchers on your topics, and cross-field neighbours |
| `get_poster_locations` | Session date and time, hall and board for each poster, live from neurips.cc, as a day-by-day route |
| `save_conversation_note` / `list_conversation_notes` | Local notes from conference conversations, linked to papers |

## Prompts

The server also ships prompt templates. In clients that support MCP prompts they appear as slash commands or in a prompt menu.

| Prompt | Argument | What you get |
| --- | --- | --- |
| `networking_brief` | your interests | Top 10 researchers, 5 conversations, 3 cross-field links, 5 technical questions and a one-page brief |
| `poster_questions` | paper id | Three questions for a poster: method, limitation, future work |
| `research_connections` | your interests | Who disagrees with whom on your topics, and what could transfer from other fields |
| `poster_route` | paper ids | A day-by-day route through your posters, with clashes flagged |
| `conversation_followup` | researcher name | A summary of your notes and two follow-ups |

## Install

Requires [uv](https://docs.astral.sh/uv/). The data ships inside the package, so nothing else is downloaded.

### Claude Code

```bash
claude mcp add --scope user neurips-2026 -- uvx --from git+https://github.com/mahdikhashan/neurips-2026-mcp-server neurips-2026-mcp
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

**Finding and reading papers**
- "List NeurIPS 2026 papers that use agents for science labs. Group them and give poster links."
- "What do NeurIPS 2026 papers say about KV cache compression? Cite paper ids."
- "Find papers that train a small language model with SFT and then RL."
- "Here is my abstract: … Find the 10 closest NeurIPS 2026 papers and tell me what each one does differently."
- "Find papers similar to p148451 in application, method, dataset, training pipeline or model size."

**Debates, gaps and research ideas**
- "Find the research question about reward hacking and summarise its checked answer and open gaps."
- "Analyse the research questions on agent memory, tool use and agent evaluation. Show where papers agree, where they disagree and what nobody has tested. Rank 5 research opportunities."
- "Using only single-author papers, find research gaps on autonomous agents that one person could work on. Check every author list."
- "Find papers that show a popular idea doesn't help as much as people think."

**At the conference**
- "I work on autonomous LLM agents, long-term memory and reinforcement learning, and I'm attending NeurIPS 2026 in person. Who should I try to meet, and what should I ask them?"
- "Give me three questions to ask at poster 138880: one on the method, one on a limitation, one on future work."
- "Who disagrees with whom on agent memory? Suggest a question that would interest both sides."
- "Where and when are posters 155719, 151649 and 151832? Plan my route and flag clashes."
- "Show me the profile of <author name>: their papers, co-authors and research questions."
- "Save a note: I talked to <author name> about memory write policies; follow up by sending the TRIM paper."
- "What did I discuss with <author name>? Suggest a follow-up message and a small joint experiment."

**Reviews**
- "Find the OpenReview discussion for the VFIG paper and tell me what the reviewers asked for." (Needs web access in your assistant: the server gives the OpenReview id, the reviews come from OpenReview.)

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

Set `NEURIPS_2026_DATA_DIR` to load the data from another folder, and `NEURIPS_2026_NOTES` to choose where conversation notes are saved (default `~/.neurips-2026-mcp/notes.jsonl`).

## Development

```bash
uv venv && uv pip install -e .
.venv/bin/python tests/smoke_test.py
.venv/bin/python tests/schedule_test.py                      # offline parser test
NEURIPS_2026_LIVE=1 .venv/bin/python tests/schedule_test.py  # also reads two live poster pages
```

## Credits

The dataset was made by Jay Alammar: <https://jalammar.github.io/neurips_2026/>. Corrections to the
data go to the source site (`feedback/?on=<page>`), not to this repository. The source says no
licence has been set for the data files yet; check the source before reusing them.
