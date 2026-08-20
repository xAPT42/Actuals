"""One agentic run, instrumented.

max_turns is the independent variable of the whole campaign. The model does not
decide when to stop: the loop does. That is what makes cost against depth a
readable curve rather than a restatement of how hard each task happened to be.

Every model call is recorded raw, as the provider reported it, next to what
LiteLLM made of it. We never trust a single source for the number we are trying
to question.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field, asdict

import litellm

from . import corpus

litellm.drop_params = True          # providers differ on which params they accept
litellm.suppress_debug_info = True


@dataclass
class CallRecord:
    trace_id: str
    turn: int
    provider: str
    model: str

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

    # the dimensions a pricing page collapses into one number
    cached_tokens: int = 0
    cache_creation_tokens: int = 0
    cache_write_tokens: int = 0
    reasoning_tokens: int = 0

    cost_litellm: float | None = None
    latency_ms: int = 0

    tool_calls: int = 0
    finish_reason: str | None = None
    error: str | None = None

    raw_usage: dict = field(default_factory=dict)


def _detail(obj, name: str, default=0):
    """Pull a field out of LiteLLM's usage detail wrappers, whatever their shape."""
    if obj is None:
        return default
    value = getattr(obj, name, None)
    if value is None and isinstance(obj, dict):
        value = obj.get(name)
    return default if value is None else value


def _record(usage, response, trace_id, turn, provider, model, latency_ms) -> CallRecord:
    prompt_details = getattr(usage, "prompt_tokens_details", None)
    completion_details = getattr(usage, "completion_tokens_details", None)

    try:
        cost = litellm.completion_cost(completion_response=response)
    except Exception:
        cost = None

    try:
        raw = usage.model_dump()
    except Exception:
        raw = dict(usage) if isinstance(usage, dict) else {}

    return CallRecord(
        trace_id=trace_id,
        turn=turn,
        provider=provider,
        model=model,
        prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
        completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
        total_tokens=getattr(usage, "total_tokens", 0) or 0,
        cached_tokens=_detail(prompt_details, "cached_tokens"),
        cache_creation_tokens=_detail(prompt_details, "cache_creation_tokens"),
        cache_write_tokens=_detail(prompt_details, "cache_write_tokens"),
        reasoning_tokens=_detail(completion_details, "reasoning_tokens"),
        cost_litellm=cost,
        latency_ms=latency_ms,
        raw_usage=raw,
    )


def run(model: str, max_turns: int, provider: str = "", trace_id: str | None = None,
        api_base: str | None = None) -> tuple[str, list[CallRecord]]:
    """Run the corpus task, stopping after max_turns model calls.

    Returns the final assistant text and one record per model call.
    """
    trace_id = trace_id or uuid.uuid4().hex
    provider = provider or model.split("/")[0]

    messages = [
        {"role": "system", "content": "You explore a repository using the tools available to you."},
        {"role": "user", "content": corpus.TASK},
    ]
    records: list[CallRecord] = []
    final_text = ""

    for turn in range(1, max_turns + 1):
        kwargs = dict(model=model, messages=messages, tools=corpus.TOOLS, tool_choice="auto")
        if api_base:
            kwargs["api_base"] = api_base

        started = time.perf_counter()
        try:
            response = litellm.completion(**kwargs)
        except Exception as exc:
            records.append(CallRecord(
                trace_id=trace_id, turn=turn, provider=provider, model=model,
                error=f"{type(exc).__name__}: {exc}",
                latency_ms=int((time.perf_counter() - started) * 1000),
            ))
            break
        latency_ms = int((time.perf_counter() - started) * 1000)

        choice = response.choices[0]
        message = choice.message
        record = _record(response.usage, response, trace_id, turn, provider, model, latency_ms)
        record.finish_reason = getattr(choice, "finish_reason", None)

        calls = getattr(message, "tool_calls", None) or []
        record.tool_calls = len(calls)
        records.append(record)

        # the context grows here, and that is the whole point of the measurement
        messages.append(message.model_dump() if hasattr(message, "model_dump") else message)

        if not calls:
            final_text = message.content or ""
            break

        for call in calls:
            name = call.function.name
            try:
                args = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            handler = corpus.DISPATCH.get(name)
            result = handler(**args) if handler else f"error: no such tool: {name}"
            messages.append({
                "role": "tool",
                "tool_call_id": call.id,
                "name": name,
                "content": result,
            })

    return final_text, records


def to_jsonl(records: list[CallRecord]) -> str:
    return "\n".join(json.dumps(asdict(r), default=str) for r in records)
