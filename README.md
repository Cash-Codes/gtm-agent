#  🎯 GTM Agent

[![CI](https://github.com/Cash-Codes/gtm-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/Cash-Codes/gtm-agent/actions/workflows/ci.yml)

Give it a company domain. It researches the company with real tools, drafts a personalized cold outbound email, checks the email against what it actually found and saves the lead with every run recorded so we can see exactly how the output was produced.

The interesting part isn't generating an email, it's knowing when *not* to, handling missing data honestly, and catching a quality regression before a customer sees it. That's where most of the effort went - **a regression catching eval, deliberate failure handling, and reproducibility.**

**Live demo**

| | |
|---|---|
| App | https://gtm-agent-orpin.vercel.app |
| API | https://gtm-agent-api-234994763820.europe-west2.run.app |

Click a sample chip (`stripe.com`, `example.com`, a dead domain…) to see the range of outcomes - a clean success, a thin company "partial" and a loud failure that refuses to invent a company.

---

## What I focused on

- **Eval** - labelled cases, a deterministic groundedness check and an LLM judge that is itself kept honest by a calibration test. The question I wanted to answer concretely, *swap the model tomorrow, quality drops - does the suite go red before a customer notices?*
- **Honest failure handling** - one clear rule (fail loud where the output would mislead, degrade quietly where it can be less personalized but still truthful) in one place.
- **Reproducibility** - every run stores the model, prompt version, token usage, latency and the full tool trace, a replay mode reruns the model step against frozen evidence.
- **Legible code** - a hand rolled agent loop we can read top to bottom, clear domain boundaries (`agent` / `domain` / `store`) and tests around the parts that matter.

What I left out and why is at the bottom.

---

## Run it

Requires **Python 3.11+**, **Node 18+** and **Docker** (for local Postgres).

```bash
cp .env.example .env        # then paste your 3 API keys (see below)
npm run setup               # postgres + python venv + deps + frontend deps
npm run dev                 # postgres + API (:8000) + web (:3000), one command
```

Open http://localhost:3000.

`npm run dev` waits for Postgres to be healthy before starting the API then runs the API and the Next.js app

### API keys

Three keys go in `.env`. All have a free tier that's plenty for this:

| Key | Where | Used for |
|---|---|---|
| `ANTHROPIC_API_KEY` | https://console.anthropic.com | the agent + the eval judge |
| `EXA_API_KEY` | https://dashboard.exa.ai | `search_web` - company context |
| `HUNTER_API_KEY` | https://hunter.io/api-keys | `enrich_company` - firmographics and a real contact |

The other defaults (`ANTHROPIC_MODEL`, `DATABASE_URL`, etc.) work out of the box for local dev.

### Without the one-command runner

<details>
<summary>Manual setup</summary>

```bash
docker compose up -d                       # Postgres on :5432

cd backend
python3.11 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000  # http://localhost:8000/docs

cd ../frontend
npm install && npm run dev                 # http://localhost:3000
```
</details>

---

## How it works

Enter a domain, the orchestrator validates it, lets the agent research and draft, checks the draft against the evidence, decides a status and persists everything.

```mermaid
sequenceDiagram
    participant UI as Next.js UI
    participant API as FastAPI
    participant Orch as Orchestrator
    participant Agent as Claude (tool-use loop)
    participant Tools as Exa / Hunter
    participant Gate as Groundedness gate
    participant DB as Postgres

    UI->>API: POST /runs { domain }
    API->>Orch: run_pipeline(domain)
    Orch->>Orch: validate domain (syntax + DNS)
    Orch->>Agent: research + draft
    Agent->>Tools: search_web / enrich_company
    Tools-->>Agent: results (or a handled failure)
    Agent-->>Orch: email + claims (each tagged with its evidence)
    Orch->>Gate: do the claims trace to tool output?
    Orch->>DB: save run + company + email (+ full trace)
    API-->>UI: status, research, email, tool trace, quality
```

**Layout**

```
backend/app/
  agent/      hand rolled Claude tool-use loop, the two tools, versioned prompts, replay
  domain/     domain validation, the groundedness gate, the orchestrator (status logic)
  store/      SQLAlchemy models, repo, session - the persistence boundary
  main.py     FastAPI routes
backend/eval/ golden cases, the judge, the calibration gate, the regression suite, a report runner
frontend/     a single plain Next.js page
```

**The agent.** A small tool-use loop (`agent/loop.py`), Claude is given the domain and two tools, decides what to call and we run them, feed the results back and repeat - capped at 4 rounds. It's hand rolled rather than a framework so every step is visible and explainable. The two tools both hit real services - **Exa** for web context, **Hunter** for firmographics and a contact. The model is told the email must only state facts it can support and to write a shorter, generic note rather than invent personalization when evidence is thin.

**The store.** Three Postgres tables, chosen so a run is fully auditable after the fact

| Table | Holds | Why |
|---|---|---|
| `runs` | status, model id, prompt version, token usage, latency, **full agent trace (jsonb)**, error | the reproducibility + debugging backbone |
| `companies` | firmographics, raw enrichment, upserted by domain | the lead record, rerunning a domain updates it |
| `emails` | subject, body, grounded flag, groundedness notes, eval scores | the deliverable & its quality record |

The agent does **not** have a `save_lead` tool, persistence is done by the orchestrator.

---

## The eval

There are two independent gates. Quality can drop for two reasons - the generator got worse or the judge drifted. We need to catch both.

If I had to pick one metric it's **groundedness**, a polished but fabricated email is worse than a plain, truthful one, so a claim that can't be traced back to the tools is the failure I most want to catch.

**1. Deterministic groundedness - catches hallucination.** The agent returns each factual claim tagged with the snippet it came from. The gate ([`domain/groundedness.py`](backend/app/domain/groundedness.py)) checks every claim actually appears in the tool output (exact or close token match). No LLM here on purpose, whether a fact came from the tools is a string matching problem, so it stays cheap and can't itself drift. The UI shows this per claim (✓/✗), so a "100%" score is auditable.

**2. LLM as judge - scores relevance, personalization, tone.** These are judgment calls, so a pinned judge (separate config, temperature 0, an anchored rubric with explicit 1.0/0.0 examples) scores each 0–1 with a one line reason. Every score is stamped with the judge's model and version so a number is always traceable.

**3. The judge is kept honest - answers "how do I stop the judge drifting?"** A small set of human scored emails ([`eval/calibration.py`](backend/eval/calibration.py)) and a meta eval that checks the judge still reproduces them within tolerance (mean absolute error < 0.25, observed baseline ≈ 0.16 on the current judge). If a model swap drifts the judge off the human anchor, that test **fails loudly** - telling us to recalibrate before trusting any score.

**4. The regression gate** ([`eval/test_eval.py`](backend/eval/test_eval.py)) runs ~6 labelled cases - a rich company, an SMB, a thin one, a dead domain, malformed input, an edge case and asserts behavior, not exact text, dead/malformed → `failed` and **no fabricated email**; rich company → grounded, with judge scores above a baseline floor.

```bash
cd backend
RUN_LIVE_TESTS=1 pytest eval/        # the gate (needs API keys)
python -m eval.report                # human-readable table for eyeballing
```

> **So, would it catch a regression before a customer?** Yes, on both axes. Swap `ANTHROPIC_MODEL` and rerun, if the generator gets worse, the per case floors trip, if the judge itself shifts, the calibration gate trips first so we don't trust bad numbers. The floors are set just below observed good (the judge wobbles a little run to run even at temp 0), so they fire on a real drop, not on noise.

---

## Failure handling

One principle, stated once and implemented in the orchestrator's status logic **fail loud where the output would mislead; degrade quietly where we can be honestly less personalized.**

| Situation | What happens |
|---|---|
| Malformed domain | Fail loud → `400` style `failed`, no agent run (don't burn tokens) |
| Dead / non-resolving domain | `failed`, actionable error, **never fabricate a company** |
| Search/enrich timeout or 5xx | Retry once with backoff, then degrade: partial evidence → `partial_success` |
| Rate limit (429) | Respect `Retry-After`, bounded backoff, if the *required* enrichment is exhausted, fail loud rather than pass off a generic email as "researched" |
| Enrichment returns nothing | Degrade quietly - honest generic email, `partial_success` - the personalization score then reflects that |
| Model invents a fact | Caught by the groundedness gate → flagged (UI shows it), not silently shipped |

The retry/timeout/429 policy lives in one place ([`agent/tools.py`](backend/app/agent/tools.py)) and a `ToolError.retryable` flag is what the agent uses to decide whether to keep going. A tool failure is fed back to the model as an error result that explicitly says "carry on, don't invent data" - so the agent degrades instead of stalling.

---

## Reproducibility & non-determinism

We can't make an LLM live web run byte for byte reproducible and pretending otherwise would be dishonest. What we *can* do is record enough to debug any run and isolate the non deterministic step.

Every run persists the **model id, prompt version, temperature, token usage, latency and the full tool trace** (the raw tool outputs the model saw). Given a run id we can see exactly what went in and what came back.

What we can't pin down: the model's own non determinism (no seed guarantee, even at temperature 0) and the live web changing under us. The mitigation is **replay mode** - rerun the drafting step against a run's *stored* evidence instead of recalling the APIs.

```bash
cd backend
python -m app.agent.replay <run_id>
```

This shows what the model writes *now* from the *same* evidence - so we can debug a bad email or A/B a prompt or model change, without the live web (or our API bill) moving underneath us.

---

## Tests

```bash
cd backend
pytest                    # fast, fully mocked - no keys, no network (36 tests)
RUN_LIVE_TESTS=1 pytest   # also runs the live eval + calibration + API smoke
```

The default suite mocks every external call (the Anthropic client, Exa/Hunter via `httpx` mock transport), so it's fast and runs anywhere. Anything that spends money or hits the network is gated behind `RUN_LIVE_TESTS=1`. Postgres is real (via Docker) even in the fast suite, since the store is part of what I want covered.

---

## Deployed

It's running so we can click it, not just read about it **API on Cloud Run, Next.js frontend on Vercel and Postgres on Supabase**. The Dockerfile binds `$PORT` and creates tables on boot, so a deploy is `gcloud run deploy --source backend`.

**Abuse fencing** (it's a public URL holding real API keys): an in-app per-IP + global rate limit on the credit-spending endpoints ([`app/ratelimit.py`](backend/app/ratelimit.py)), `--max-instances 2` on Cloud Run as a hard cost ceiling, and spend-capped keys as the backstop. The limiter is in-memory (per-instance) — a shared limiter (Redis) is the production upgrade.

---

## Questions I'd answer before production

A few calls I'd want a product/eng decision on rather than guess:

- What groundedness threshold should auto send an email vs route it to a human?
- How often should the judge be recalibrated against fresh human scored examples?
- Should `partial_success` emails be sent or held back?
- Which failure modes warrant human review vs a silent retry?

---

## Tradeoffs & what I left out

Made on purpose:

- **Hand rolled agent loop, not LangGraph** - The orchestration requirements fit in ~100 lines of code. Introducing a workflow framework would add abstractions without improving reliability or debuggability for this scope.
- **`save_lead` is not a tool** - Persistence is deterministic orchestration. Correctness of saving a lead shouldn't depend on the model choosing to call a tool.
- **Groundedness is deterministic, not an LLM** - Factual traceability is a string matching problem, using an LLM there would be slower, costlier and subject to the same drift the eval is trying to catch. The LLM is reserved for the genuinely subjective scores (relevance/personalization/tone).
- **Domain validation uses DNS, not an HTTP fetch** - Real company sites block bots or 403 a HTTP check would false positive "dead" on real companies. DNS resolution is cheaper and definitive for the failure we care about (a nonexistent domain). A domain that resolves but has thin content isn't a validation failure, that's the "near invisible company" case the agent handles downstream.
- **`claude-sonnet-4-6`, not Opus** - Sonnet still accepts a `temperature` parameter, which I rely on for a deterministic (temp 0) judge, the latest Opus models drop it. Sonnet is also cheaper for the repeated calls the eval makes. Model id is one line in config swapping it (and rerunning the eval) is the whole point.
- **Eval runs offline, not in the request path** -  The regression suite is the source of truth and stays out of production latency/cost. The UI's "Run judge" button is a separate, on demand convenience that reuses the same pinned judge, it's a live read, not the gate.
- **Synchronous runs** - A run takes ~10–30s, for a demo a synchronous request is the simplest honest thing. Production would move the slow, flaky enrichment behind a job queue and stream progress to the UI.

---

## License

MIT with the **Commons Clause** - you're free to read, run, evaluate and modify it, you can't sell it or offer it as a paid hosted service. See [LICENSE](LICENSE).
