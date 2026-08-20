"""Run the same task at increasing loop depth and write one JSONL line per call.

Usage:
    python -m measure.harness.campaign --model ollama/mistral --depths 1-8 --reps 5
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from . import agent

DATA = Path(__file__).resolve().parents[1] / "data"


def parse_depths(spec: str) -> list[int]:
    if "-" in spec:
        lo, hi = spec.split("-", 1)
        return list(range(int(lo), int(hi) + 1))
    return [int(x) for x in spec.split(",")]


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True, help="e.g. ollama/mistral, gpt-4o-mini, claude-3-5-haiku-latest")
    p.add_argument("--depths", default="1-8")
    p.add_argument("--reps", type=int, default=5)
    p.add_argument("--api-base", default=None)
    p.add_argument("--label", default=None, help="name of the output file, defaults to the model")
    args = p.parse_args()

    if args.model.startswith("ollama/") and not args.api_base:
        args.api_base = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")

    depths = parse_depths(args.depths)
    label = args.label or args.model.replace("/", "_").replace(":", "-")
    DATA.mkdir(parents=True, exist_ok=True)
    out = DATA / f"{label}.jsonl"

    campaign_id = uuid.uuid4().hex[:8]
    started = time.time()
    total_runs = len(depths) * args.reps
    done = 0

    print(f"campaign {campaign_id}  model={args.model}  depths={depths}  reps={args.reps}")
    print(f"writing to {out}\n")

    with out.open("a") as fh:
        for depth in depths:
            for rep in range(args.reps):
                trace_id = uuid.uuid4().hex
                t0 = time.perf_counter()
                text, records = agent.run(
                    args.model, max_turns=depth, trace_id=trace_id, api_base=args.api_base
                )
                wall_ms = int((time.perf_counter() - t0) * 1000)
                done += 1

                run_cost = sum(r.cost_litellm or 0 for r in records)
                errors = sum(1 for r in records if r.error)

                for r in records:
                    row = asdict(r)
                    row.update(
                        campaign_id=campaign_id,
                        max_turns=depth,
                        rep=rep,
                        recorded_at=datetime.now(timezone.utc).isoformat(),
                        finished=bool(text),
                    )
                    fh.write(json.dumps(row, default=str) + "\n")
                fh.flush()

                flag = f"  {errors} error(s)" if errors else ""
                print(
                    f"  [{done:>3}/{total_runs}] depth={depth} rep={rep}  "
                    f"calls={len(records)}  ${run_cost:.6f}  {wall_ms:>6}ms{flag}"
                )

    print(f"\ndone in {time.time() - started:.0f}s  ->  {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
