# Method

## The question

A pricing page quotes a rate per million tokens. An agentic workload does not
consume tokens in one call, it consumes them across a loop that replays its own
accumulated context. This document records how the gap between the two was
measured, so the numbers can be reproduced or contradicted.

## The independent variable

`max_turns`, not the model.

If an agent is allowed to decide when it stops, loop depth becomes a dependent
variable and cost against depth stops being interpretable: an agent that runs
three turns on an easy task and twelve on a hard one tells you that hard tasks
are hard, not how cost accumulates. The harness caps the loop from the outside
and sweeps that cap.

## Controls

- **A frozen corpus.** `measure/harness/corpus.py` holds a fixed synthetic
  repository. The task, the files and the tool definitions are identical across
  every run, every depth and every provider.
- **Repetition.** Each depth is repeated so that variance is measurable. A P95
  cannot be computed from one sample, and the tail is the number that predicts
  an invoice.
- **Small models.** The curvature comes from the architecture of the loop, not
  the size of the model. Measuring with the cheapest model of each provider
  keeps the campaign under ten dollars without changing the shape of the result.

## What is recorded

One line per model call, in JSONL:

| Field | Why |
|---|---|
| `prompt_tokens`, `completion_tokens` | the headline numbers |
| `cached_tokens` | billed at a reduced rate |
| `cache_creation_tokens`, `cache_write_tokens` | often billed above the input rate |
| `reasoning_tokens` | billed as output, invisible to the user |
| `cost_litellm` | what the pricing layer computed |
| `raw_usage` | what the provider actually returned |
| `trace_id`, `turn`, `latency_ms` | position in the loop |

`cost_litellm` and `raw_usage` are both kept deliberately. The premise under
test is that a reported cost may not match a billed cost, so trusting a single
source would be circular. Three numbers are compared: what the provider
reported, what the pricing layer computed, and what the invoice charged.

## A trap worth naming

The three major providers report cached tokens with three different
conventions. On one, cached tokens are already inside the prompt total and must
be subtracted before pricing. On another they are excluded and must be added.
A third reports them as a subset and bills its thinking tokens at the output
rate. Getting this backwards halves or doubles the result. The harness reads
the normalised fields and keeps the raw response so the normalisation can be
checked rather than assumed.

## Analysis

`measure/analysis/analyze.py` groups calls into runs, averages each depth, and
fits both a linear and a quadratic model to cumulative input against depth,
reporting both R² values. The shape is reported as a measurement, with its
residuals, not as a claim.

## Reproducing

```bash
python -m measure.harness.campaign --model ollama/mistral --depths 1-8 --reps 5
python -m measure.analysis.analyze measure/data/ollama_mistral.jsonl
```

No provider key is needed for the local model. Provider rates move; pull them
from the official pricing pages on the day you measure, and record the date
alongside the result.

## Findings

Pending. Results and the dataset land in `measure/results/` as each campaign
completes.
