# Actuals

**The meter that tells you what an AI action actually cost, and whose it was.**

A pricing page quotes a rate per million tokens. Nobody consumes tokens. People
consume *actions*, and in an agentic system one action is a loop: the model
calls a tool, reads the result, and calls again, replaying the accumulated
context every turn. The rate on the page is accurate. It is also not the price
you pay.

Actuals sits in front of your model calls, groups them back into the action a
person asked for, prices every billing dimension the pricing page collapses,
and binds each action to the identity that caused it in a way that cannot be
rewritten by the caller.

---

## The two problems

**Cost is not predictable from the rate.** Every turn replays the context
accumulated so far, so cost per turn grows with the turn number and cumulative
cost grows with the square of loop depth. Budgeting an agentic workload on its
average cost is like risk-managing an option book on its delta alone.

**Cost is not attributable.** The `user` field on a completion request is set
by the caller and verified by nobody. Any client can rewrite it and move its
spend onto a colleague. Existing gateways document this themselves. When the
invoice arrives it says "API usage", and the largest line item belongs to no
one.

---

## What it does

- **Groups calls into actions.** A trace id propagates through the loop,
  including across nested agents, so 41 model calls roll up to the one request
  a person made.
- **Prices every dimension.** Input, cached input, cache writes, reasoning
  tokens and output, kept separate rather than summed into one number. The
  three major providers report these with three different conventions; Actuals
  normalises them and records the raw response next to the normalised one.
- **Signs the attribution.** Identity travels in a signed `tracestate` header,
  the W3C Trace Context extension point. A request whose body claims a
  different identity is refused, not silently accepted.
- **Enforces before the call leaves.** Alert at a threshold, refuse at the cap,
  and require explicit consent from the budget owner to go past it. Observing
  cost after the fact does not stop a runaway loop.
- **Reconciles against the invoice.** The provider invoice is the only ground
  truth. Actuals extracts it deterministically and shows measured against
  billed, line by line, including what it could not attribute.

---

## Measurement

The claims above are measured, not asserted. The harness in `measure/` runs one
fixed task against a frozen corpus at increasing loop depth, with `max_turns` as
the independent variable so the model never decides when to stop. Every call is
recorded raw, as the provider reported it, alongside what the pricing layer made
of it.

```bash
python -m measure.harness.campaign --model ollama/mistral --depths 1-8 --reps 5
python -m measure.analysis.analyze measure/data/ollama_mistral.jsonl
```

The analysis fits a linear and a quadratic model to cumulative input against
depth and reports both R² values, so the shape of the curve is a result rather
than a claim. Full method and findings in [`docs/methodology.md`](docs/methodology.md).

---

## Running it

```bash
git clone https://github.com/xAPT42/Actuals
cd actuals
cp .env.example .env        # add your provider keys and Supabase project
docker compose up
```

The gateway listens on `:8000` and speaks the OpenAI chat completions API, so
pointing an existing codebase at it is one environment variable:

```bash
OPENAI_BASE_URL=http://localhost:8000/v1
ACTUALS_KEY=ak_live_...
```

Nothing else about your code changes. Actuals never holds your provider keys in
its own store; it forwards the call and records what came back.

---

## Architecture

| Piece | What it is |
|---|---|
| `gateway/` | FastAPI in the call path. Chain collection, signed attribution, budget enforcement. |
| `measure/` | The measurement harness, the corpus, and the analysis. |
| `reconcile/` | Invoice extraction and matching against measured spend. |
| `demo/` | The interface. |
| `docs/` | Method, findings, and the data model. |

Data, auth and realtime run on Supabase (Postgres with row level security), so
a developer sees their own actions and a team lead sees their team, enforced in
the database rather than in application code.

---

## Status

Early. The measurement harness and the analysis are working; the gateway and
the interface are in progress. Interfaces will change.

## Licence

Copyright (C) 2026 Imane Dablaq

Licensed under the [GNU Affero General Public License v3.0](LICENSE). You may
run, modify and self-host it freely. If you offer it to others as a network
service, your modifications have to be available under the same terms.
