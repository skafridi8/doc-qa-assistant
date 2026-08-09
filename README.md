# doc-qa-assistant

An internal Q&A assistant that answers employee questions about company documents
— and, crucially, **refuses to answer when the documents don't contain the answer**.
Every claim it makes cites the file and section it came from, every question it
handles is logged for audit, and the whole thing is measured by an evaluation
harness that reports a hallucination rate.

## The business problem

Every company accumulates a pile of documents that nobody can navigate: an HR
handbook, a security policy, three product manuals, a support SLA, a runbook, a
couple of FAQs. The information is *there*. Finding it is the problem.

So people don't look. They ask a colleague, or they guess. In practice that means:

- **The same questions get asked repeatedly.** "How many PTO days do I get?" "Can
  I use my own laptop?" "How fast do we have to respond to an S1?" Someone senior
  answers them again, from memory, and their memory is a year out of date.
- **Answers arrive without a source.** If a manager says the hotel cap is $200 and
  the policy says $250, nobody finds out until Finance rejects the expense.
- **Some questions span documents.** "An S1 has been open 40 minutes — escalate,
  and is a postmortem required?" is answered by two different documents, and
  nobody reads both.

The obvious fix is to point a chatbot at the documents. The obvious fix has an
obvious failure mode: **a language model asked a question it cannot answer will
usually invent something plausible.** For an internal policy tool that is worse
than no tool at all, because a confident wrong answer about parental leave or a
security rule gets acted on. People believe internal tools.

So the hard requirement here isn't "answer questions". It's **answer questions
you can prove, and say "I don't know" the rest of the time.** Everything in this
project — the citations, the relevance floor, the eval harness, the audit log —
exists to make that requirement testable rather than aspirational.

## What it does

Ask a question in plain English. The assistant:

1. **Finds** the most relevant passages across the document set by meaning, not
   keyword — "can I work from Spain for a month?" finds the remote work policy
   without either word appearing in it.
2. **Answers** using only those passages, with a bracketed citation on every fact.
3. **Declines** when the documents don't cover the question, rather than guessing.
4. **Shows its sources** — file, section, and similarity score — so any answer can
   be checked in one click.
5. **Logs everything** — question, retrieved chunks and their scores, answer,
   latency, token counts — to a local SQLite table.

```
You:  An S1 ticket has been open for 40 minutes without resolution.
      Should it be escalated, and will a postmortem be required?

Bot:  Yes. S1 tickets are escalated to Engineering if unresolved 30 minutes
      after first response [6]. A postmortem is required for every S1, due
      within 5 business days of resolution [1].

      Sources (2 cited of 8 retrieved)
      [6] support-escalation-runbook.md › When to escalate     0.383
      [1] support-escalation-runbook.md › After resolution     0.733
```

```
You:  What is Meridian Logistics' current stock price?

Bot:  I don't know based on the provided documents.
```

That second response is the feature, not a limitation.

## What is RAG, and why use it here

A language model knows what was in its training data. It does not know your PTO
policy, and if you ask, it will produce a confident, well-written, invented
answer.

**Retrieval-Augmented Generation** fixes this by splitting the job in two:

- **Retrieval** — a search step finds the passages in *your* documents most
  relevant to the question. This is done with **embeddings**: each passage is
  converted to a vector capturing its meaning, and the question is converted the
  same way. Passages whose vectors sit closest to the question's are retrieved.
  Because it matches on meaning rather than keywords, "can I work from Spain for a
  month?" retrieves a policy section that never uses either word.
- **Generation** — those passages are handed to the model along with the question
  and a firm instruction: *answer only from this text; if it isn't here, say so.*

The model's job shrinks from "know everything" to "read these five paragraphs and
answer". That is a task models are reliable at, and it is why the answers can be
cited: the system knows exactly which passages it supplied.

The alternative — fine-tuning a model on your documents — is slower, far more
expensive, has to be redone whenever a policy changes, and still cannot cite a
source. RAG updates by re-running one ingest command.

## Architecture

```mermaid
flowchart TB
    subgraph Ingest["Ingestion — run once, and after any document change"]
        direction LR
        D[data/documents/<br/>16 markdown files] --> C[chunk<br/>heading-aware, 800 chars<br/>150 overlap]
        C --> E[embed locally<br/>all-MiniLM-L6-v2]
        E --> V[(Chroma<br/>vector store)]
    end

    subgraph Query["Every question"]
        direction TB
        Q[Question] --> G1{"validate<br/>length, control chars"}
        G1 -->|invalid| R1[422]
        G1 -->|ok| S[embed + semantic search<br/>top 8 chunks]
        S --> G2{"best score<br/>&ge; 0.25?"}
        G2 -->|no| AB["I don't know<br/>no LLM call, 0 tokens"]
        G2 -->|yes| GEN[Claude<br/>answer only from context<br/>cite every fact]
        GEN --> A[Answer + citations]
    end

    V -.->|semantic search| S
    A --> LOG[(SQLite<br/>query_log)]
    AB --> LOG

    API["FastAPI /ask"] --> Query
    UI[Streamlit chat UI] -->|HTTP| API
    EV["eval/run_eval.py<br/>21 graded questions"] --> Query
```

Three defences against hallucination, each catching what the others cannot:

| Layer | Catches | Measured behaviour |
|---|---|---|
| **Input validation** | Malformed and abusive input | Rejects empty, sub-3-char, >1000-char, and control characters |
| **Relevance floor** | Questions the corpus is nowhere near | Off-domain questions score 0.07–0.11 and abstain **without calling the model** — 171 ms, zero tokens |
| **Grounding prompt** | On-topic questions the documents don't answer | "Meridian's stock price" retrieves company-flavoured chunks at 0.47, above any usable threshold — only the model can reject this |

That middle row is worth dwelling on. The relevance floor was calibrated against
the real corpus rather than guessed: answerable questions score 0.53–0.75, and
off-domain ones 0.07–0.11, so 0.25 separates them cleanly. But questions phrased
in *company vocabulary* that the documents simply don't answer score around 0.47 —
they retrieve plausible-looking chunks, and always will. **No threshold separates
those from real questions.** Raising the floor to catch them would start rejecting
legitimate questions, which is the worse failure. So that case is handed to the
grounding prompt instead. Two layers, each doing what it is actually good at.

## Results

From the committed report in [`eval/reports/`](eval/reports/), 21 questions:

| Metric | Result |
|---|---|
| **Pass rate** | **20/21 — 95.2%** |
| **Hallucination rate** | **0.0%** — never answered an unanswerable question |
| Single-document lookups | 15/15 |
| Cross-document synthesis | 2/3 |
| Correct abstentions | 3/3 |

The one failure is real and left visible rather than tuned away: on a three-part
synthesis question the model gets the escalation rule right but omits the
postmortem deadline. Every failure in the report quotes the full retrieved
context, so the next person can tell a retrieval problem from a generation one.

**The committed baseline was run against a local model (`phi4` via Ollama), not
Claude**, because the machine it was built on had no API key. Claude Haiku 4.5 is
still the configured default. That the harness discriminates between models is the
point of having it: `qwen2.5-coder:7b` scored 85.7% on the same set, failing by
misreading a markdown SLA table.

### What the eval harness actually changed

An eval you don't act on is decoration. Three things in this repo exist because
the harness found them:

1. **The scorer was replaced.** The first version scored answers by embedding
   similarity against the expected answer. Measuring it showed correct answers
   scoring anywhere from **0.30 to 0.95**, while the single genuinely *wrong*
   answer scored **0.51** — overlapping populations, so no threshold could
   separate them, and 5 of 7 reported "failures" were correct answers marked
   wrong. It was measuring phrasing overlap, not correctness. It was replaced with
   deterministic fact coverage: each question lists the facts an answer must
   contain, and the scorer checks for them. Still needs no API key, and now tests
   what the question is actually asking for.

2. **`TOP_K` went from 5 to 8.** A question with two intents ("should it be
   escalated, *and* is a postmortem required?") produces a single averaged
   embedding, and the dominant intent crowds out the other — the escalation rule
   sat at rank 6 while the postmortem section took rank 1. Asked on its own, that
   same chunk ranks first, so the information was always retrievable and the
   window was simply too narrow. Costs ~600 extra input tokens, about **$0.0006**
   a question on Haiku.

3. **Ollama's temperature was pinned to 0.** Its 0.8 default is tuned for
   open-ended chat; for extraction from supplied text it showed up as facts
   silently dropped between runs, and made eval runs unreproducible.

## Cost

Embeddings run locally, so they are free and need no API key. Only generation
costs anything.

Measured prompt size at `TOP_K=8` is ~1,230 input tokens per question (mean over
three representative questions), with answers around 250 output tokens.

| Model | Per question | 21-question eval run (answers + judge) |
|---|---|---|
| **Claude Haiku 4.5** (default) | ~$0.0025 | ~$0.06 |
| Claude Sonnet 5 | ~$0.005 | ~$0.12 |
| Local via Ollama | $0.00 | $0.00 |

Building and demoing this end to end costs well under a dollar. Haiku 4.5 is the
default deliberately: answering from eight short retrieved passages is extraction
and summarisation, not reasoning, so the cheapest current model is the right tool.
Change `ANTHROPIC_MODEL` in `.env` if a harder corpus needs more.

## Setup

**Prerequisites:** Python 3.11+, and either an Anthropic API key *or* [Ollama](https://ollama.com)
running locally.

```bash
git clone https://github.com/skafridi8/doc-qa-assistant.git
cd doc-qa-assistant

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env               # Windows: copy .env.example .env
```

Put your key in `.env`:

```ini
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
```

Or run with no key and no cost:

```ini
LLM_PROVIDER=ollama
OLLAMA_MODEL=phi4
```

Then build the index and start both processes:

```bash
python -m rag.ingest                      # 16 documents -> 129 chunks, ~30s first run
uvicorn rag.api:app --reload              # terminal 1 — API on :8000
streamlit run app/streamlit_app.py        # terminal 2 — UI on :8501
```

The first ingest downloads the ~90 MB embedding model. After that it is offline.

### Check retrieval without spending anything

Before involving a model at all, inspect what search returns. If the wrong
passages come back here, no amount of prompt engineering downstream will fix the
answer:

```bash
python -m rag.retriever "how many days of paid time off do I get"
```

```
[1] 0.640  hr-pto-and-leave-policy.md -- Annual paid time off
[2] 0.520  hr-pto-and-leave-policy.md -- Company holidays
[3] 0.517  faq-new-employees.md -- When do I get paid?
```

## Adding your own documents

The sample corpus is a fictional logistics company. To use your own:

1. Drop `.md` or `.txt` files into `data/documents/`. Subdirectories are fine.
2. Re-run `python -m rag.ingest`. The collection is rebuilt from scratch, so
   edited and deleted documents are handled correctly — running it twice produces
   the same store, not a duplicated one.
3. Restart the API so it picks up the new store.

**Structure your documents with markdown headings.** Chunking splits on headings
before packing text into windows, and prefixes each chunk with its heading — so a
passage reading "22 days per year" is stored as "Annual paid time off — 22 days
per year" and is actually findable. A wall of unstructured text still works, but
retrieves noticeably worse.

If you swap the corpus, **replace `eval/questions.yaml` too**. The eval set is
specific to these documents; run it against a different corpus and every question
correctly fails. CI has a job that fails the build if the eval set references
facts absent from the documents, so drift gets caught at push time.

Tuning knobs live in `.env`: `CHUNK_SIZE`, `CHUNK_OVERLAP`, `TOP_K`,
`MIN_RELEVANCE`. Change one at a time and re-run the eval — that is what it is for.

## Running the evaluation

```bash
python -m eval.run_eval --scorer facts    # deterministic, no API key, free
python -m eval.run_eval --scorer judge    # Claude grades each answer, ~$0.11
```

Both write a timestamped markdown report to `eval/reports/` and exit non-zero if
anything failed, so either works as a CI gate.

- **`facts`** checks that the facts listed in each question's `must_include` appear
  in the answer. Deterministic, instant, free, reproducible by anyone.
- **`judge`** sends the question, expected answer, and actual answer to Claude for
  a 1–5 grade. Closest to a human reading the output, and the only scorer that
  catches an answer which is fluent, well-cited, and wrong.

Reports include the pass rate, a per-category breakdown, the hallucination rate,
token totals, and — for every failure — the question, expected and actual answers,
the grader's reasoning, and the full list of retrieved chunks with scores.

## Testing

```bash
pytest -v        # 74 tests, ~0.5s, no API key, no model download
```

The suite covers chunking (size budget, overlap, heading metadata, no content
lost, empty and table-only edge cases), retrieval mechanics (ordering, `top_k`
clamping, metadata round-trip, empty store), and guardrails (validation, the
relevance floor, citation parsing, abstention detection).

It runs offline because a stub hash embedder stands in for sentence-transformers
and Chroma runs in memory. CI installs `requirements-ci.txt`, which deliberately
omits `torch`, `sentence-transformers`, and `anthropic` — the suite passing
without them is the proof that it needs neither a key nor a model download.

The most important test asserts that the relevance floor prevents the model being
called *at all*, using a spy provider. Checking only the returned text would pass
even if the model ran and was ignored — which would mean paying for tokens on
every unanswerable question and leaving a hallucination path open.

## Observability

Every question is logged to `data/observability.db`:

```bash
curl localhost:8000/stats | jq .summary
```

```json
{
  "total_queries": 42,
  "abstentions": 6,
  "errors": 0,
  "avg_latency_ms": 2840.5,
  "total_input_tokens": 98240,
  "total_output_tokens": 6180
}
```

Each row stores the retrieved chunks and their scores alongside the answer.
"That answer looked wrong" is not investigable without knowing what the model was
shown, so the log records the evidence, not just the verdict.

## API

| Endpoint | Purpose |
|---|---|
| `POST /ask` | Answer a question. Returns the answer, citations, sources with scores, token counts, and latency |
| `GET /health` | Liveness *and* readiness — reports indexed chunk count, since a healthy process with an empty store cannot answer anything |
| `GET /stats` | Aggregate usage and recent queries |
| `GET /docs` | Interactive OpenAPI documentation |

```bash
curl -X POST localhost:8000/ask \
  -H 'Content-Type: application/json' \
  -d '{"question": "How many PTO days do I get?"}'
```

## Project layout

```
doc-qa-assistant/
├── data/documents/          16 markdown documents (the sample corpus)
├── rag/
│   ├── config.py            env-driven settings; calibration notes live here
│   ├── chunking.py          heading-aware splitting — pure stdlib, fully testable
│   ├── embeddings.py        Embedder protocol + local sentence-transformers
│   ├── vectorstore.py       Chroma access and distance -> score conversion
│   ├── ingest.py            load -> chunk -> embed -> persist
│   ├── retriever.py         semantic search (also a CLI for inspecting quality)
│   ├── llm.py               LLMProvider protocol; Anthropic and Ollama backends
│   ├── generate.py          grounded prompt, citation parsing, abstention detection
│   ├── guardrails.py        input validation and the relevance floor
│   ├── observability.py     SQLite query log
│   ├── pipeline.py          the one ask() shared by API, CLI, and eval
│   └── api.py               FastAPI
├── app/streamlit_app.py     chat UI with expandable, scored citations
├── eval/                    21 graded questions, two scorers, markdown reports
├── tests/                   74 offline tests
└── .github/workflows/ci.yml pytest on 3.11-3.13 + eval-set integrity check
```

`pipeline.py` holds the single `ask()` implementation used by the API, the CLI,
and the eval harness. If the harness reproduced the pipeline instead of calling
it, the eval numbers would describe a copy rather than the shipped system.

## Known limitations

Stated plainly, because a portfolio project that claims no weaknesses hasn't been
measured properly.

- **Multi-intent questions retrieve unevenly.** One question produces one
  embedding, so "should this be escalated, and is a postmortem required?" gets an
  average of both intents and the dominant one crowds the other down the ranking.
  Raising `TOP_K` to 8 mitigates it; query decomposition would fix it properly.
- **Retrieval is dense-only.** There is no keyword/BM25 hybrid, so an exact rare
  token — a specific error code, a SKU — can rank below a semantically fuzzy
  match. Hybrid search is the standard next step.
- **No reranker.** A cross-encoder over the top 8 would improve ordering, at
  roughly 100 ms and no API cost.
- **No conversational memory.** Each question is answered independently;
  follow-ups like "what about for contractors?" are not resolved against the
  previous turn.
- **Chunking is tuned for markdown.** PDF, DOCX, and HTML ingestion would each
  need a loader, and tables split awkwardly at any chunk size.
- **The abstention wording is matched loosely.** A model that declines in its own
  words rather than the specified sentence may be recorded as having answered.

## Tech stack

Python 3.11+ · Chroma · sentence-transformers (`all-MiniLM-L6-v2`) · Anthropic
Claude · Ollama · FastAPI · Streamlit · Pydantic · SQLite · pytest · GitHub Actions
