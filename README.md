# 10-K Knowledge Graph QA

Builds a knowledge graph from the latest 10-K of 40 US public companies (4 sectors x 10) and answers questions by traversing the graph, not by vector search. Every answer cites its document and PDF page, or abstains when the fact is not in the graph. Repo: https://github.com/bomb-rajas/sec-10k-knowledge-graph

![10-K knowledge graph](kg-visualization/kg-explorer.png)

*Sectors, companies, facts and entities. [Open the interactive explorer](kg-visualization/explorer.html) (single file, works offline).*

## Quick start

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env        # optional: GROQ_API_KEY, GEMINI_API_KEY (only needed to rebuild entities)
.venv/bin/python -m src.query "What was Apple's total net sales in fiscal 2026?"
.venv/bin/python -m src.evaluate     # reproduces the results below from graph/kg.json, no keys
.venv/bin/python -m pytest -q        # 273 tests
```

## Run it step by step

**1. Set up** (the built graph `graph/kg.json` is already in the repo; no keys, downloads or build step needed):

```bash
git clone https://github.com/bomb-rajas/sec-10k-knowledge-graph.git && cd sec-10k-knowledge-graph
python -m venv .venv && .venv/bin/pip install -r requirements.txt
```

Optional, only if you change `data/facts` or `data/entities`: rebuild the graph with `.venv/bin/python -m src.build_graph`.

**2. Ask a question** (answer, fact IDs, document and page):

```bash
.venv/bin/python -m src.query "What was Apple's net income in fiscal 2025?"
.venv/bin/python -m src.query "Which of Apple, Microsoft and Alphabet had the highest net income in fiscal 2025?"
.venv/bin/python -m src.query "Who audits Microsoft?"
.venv/bin/python -m src.query "What was Visa's gross profit in fiscal 2026?"   # not in the graph: abstains with a reason
.venv/bin/python -m src.query --json "What was Apple's net income in fiscal 2025?"   # full plan + citations as JSON
```

**3. Query the graph directly** (traverse nodes and edges, no search index):

```bash
.venv/bin/python - <<'PY'
from src import graph
G = graph.load_graph()                                  # NetworkX MultiDiGraph
print(G.nodes["AAPL"])                                  # Company node
for _, fact, e in G.out_edges("AAPL", data=True):       # Company -HAS_FACT-> Fact
    if e["rel"] == "HAS_FACT" and "NetIncome" in fact:
        n = G.nodes[fact]
        print(fact, n["value"], n["doc"], "p.", n["page"], "validated:", n["validated"])
PY
```

**4. Score the benchmarks** (writes `metrics.json` and `per_question.csv`):

```bash
.venv/bin/python -m src.evaluate                                                  # main Q01-Q29 -> report/
.venv/bin/python -m src.evaluate --bench fresh.json --out report/fresh_final      # unseen F01-F15
.venv/bin/python -m src.evaluate --bench heldout.json --out report/heldout_final  # held-out H01-H15
```

## Pipeline

| Step | Command | Output |
|---|---|---|
| 1. Download 10-K (HTML to PDF) + XBRL | `python -m src.download` | `data/pdfs`, `data/xbrl` |
| 2. Parse PDFs page by page | `python -m src.parse` | `data/parsed` |
| 3. Extract numeric facts from tables | `python -m src.extract` | `data/facts` |
| 4. Extract entities with an LLM | `python -m src.entities` | `data/entities` |
| 5. Build the graph | `python -m src.build_graph` | `graph/kg.json` |
| 6. Ask / evaluate | `python -m src.query "..."`, `python -m src.evaluate` | `report/` |

Plus `python scripts/render_kg.py` to regenerate the explorer.

## Repo map

| Folder | Contents |
|---|---|
| `config` | the 40 companies, metric definitions |
| `data` | `pdfs` (gitignored), `parsed` text, `facts` (numbers read from PDF tables), `entities` (people, auditor, HQ, segments extracted by LLM from text and grounded), `xbrl` (gitignored) |
| `graph` | `kg.json`, the built graph |
| `src` | pipeline, planner, query |
| `benchmark` | `benchmark.json` (Q01-Q29), `fresh.json` (F01-F15, unseen), `heldout.json` (H01-H15), `gold_review.md` |
| `report` | `metrics.json`, `per_question.csv` for the main set; `fresh_final/`, `heldout_final/` for current scores; `fresh/`, `heldout_baseline/`, `heldout_after/` frozen from the original runs |
| `results` | `results.pdf` |
| `kg-visualization` | explorer and graph images |
| `scripts`, `tests` | report/render helpers, pytest suite |

## Results

Three question sets, all with gold written from PDF page text (not from the graph). Two of them guided fixes, so only the unseen set measures how well the system handles new questions.

| Set | Role | n | Correct | Accuracy | Precision | Recall |
|---|---|---|---|---|---|---|
| **Unseen F01-F15** (`fresh.json`) | **Test.** Written after all fixes, scored once, no code changed for it | 15 | **12/15** | **80.0%** | 1.00 | 0.97 |
| Main Q01-Q29 (`benchmark.json`) | Dev. Failures were inspected and fixed | 29 | 27/29 | 93.1% (96.4% of 28 scored) | 1.00 | 1.00 |
| Held-out H01-H15 (`heldout.json`) | Dev after use. 9/15 before fixes, 8/15 after the first round, 15/15 after fixes guided by its failures | 15 | 15/15 | 100% | 1.00 | 1.00 |

By type:

| | Unseen F01-F15 | Main Q01-Q29 |
|---|---|---|
| Single fact | 5/5 | 10/10 |
| Multi-hop | 3/5 | 8/10 (8/9 scored) |
| Cross-filing | 4/5 | 9/9 |

Expected abstentions: 2 of 2 (unseen), 3 of 3 (main). The unseen score was 12/15 when first run on 23 Nov and is 12/15 on the current code (`report/fresh/`, `report/fresh_final/`).

Honest note: Q01-Q29 were chosen after seeing the extractor's known gaps and used to guide fixes, so 93% is optimistic; 80% on the unseen set is the better estimate. The sets are small (one unseen question is 6.7 points). Gold is AI-drafted and AI-reviewed (`verified: false`); the author verifies it by hand.

## Known gaps

- Metrics such as GrossProfit, R&D and OperatingIncome are missing for companies that do not report them as a line item.
- Multi-hop questions are the weakest type: Q13 (segment values are not stored) and unseen F09 (the planner cannot add two different metrics, so Meta capex plus R&D returns capex only).
- Fiscal-year labels can shift for retailers with 52/53-week years: unseen F10 and F11 (Home Depot, Target) return the neighbouring year's value.
- Only the latest 10-K per company, so no long time series.

## XBRL (validation only)

XBRL is the SEC's machine-readable copy of a filing's numbers. The task asks for PDF-only parsing, so XBRL is used only to check the PDF-extracted facts: a fact is flagged validated when it matches XBRL for the same period (983/983 compared match). XBRL never supplies an answer.

## AI tools and where the author made the decisions

The author decided what to build and the rules it had to follow; AI wrote the code.

- The author wrote the project spec: the schema (Company, Sector, Filing, Fact, Metric, Period, Segment, Person, Org, Location), the fact ID format `TICKER|Metric|FY`, the 40 companies across 4 sectors, the folder layout and the timebox plan.
- The author set the hard rules: parse PDFs only (EDGAR HTML converted to PDF with headless Chrome, never parsed for facts); XBRL only to validate, never to supply answers; answer by graph traversal, not vector search; free LLM tiers only; gold is never edited to fit output.
- The author supplied the Groq and Gemini keys and chose Groq as primary with Gemini as fallback after testing which models worked.
- The author set the process: AI works as Implementer and Verifier, review and test after each milestone, honest failure analysis, question selection disclosed.
- The author asked for the blind second-model gold review and approved the planner and parser fixes after seeing the failure diagnosis.
- The author asked for the interactive knowledge graph explorer and the minimal results PDF, and published the repo.
- The author verifies the gold by hand.
