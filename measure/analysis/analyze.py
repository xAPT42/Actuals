"""Read a campaign's JSONL and answer the question the pricing page cannot.

    python -m measure.analysis.analyze measure/data/ollama_qwen2.5-1.5b.jsonl

Reports, per loop depth: cumulative input tokens and cost, the growth per turn,
and a linear against quadratic fit. If the quadratic fit explains the data and
the linear one does not, the claim is measured rather than asserted.
"""

from __future__ import annotations

import argparse
import json
import statistics as stats
import sys
from collections import defaultdict
from pathlib import Path


def load(path: Path) -> list[dict]:
    rows = []
    with path.open() as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def fit(xs: list[float], ys: list[float], degree: int) -> tuple[list[float], float]:
    """Least squares fit of the given degree, returned with its R squared."""
    n = degree + 1
    # normal equations, small enough to solve by elimination
    A = [[sum(x ** (i + j) for x in xs) for j in range(n)] for i in range(n)]
    b = [sum(y * x ** i for x, y in zip(xs, ys)) for i in range(n)]

    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(A[r][col]))
        if abs(A[pivot][col]) < 1e-12:
            return [0.0] * n, 0.0
        A[col], A[pivot] = A[pivot], A[col]
        b[col], b[pivot] = b[pivot], b[col]
        for r in range(col + 1, n):
            factor = A[r][col] / A[col][col]
            for c in range(col, n):
                A[r][c] -= factor * A[col][c]
            b[r] -= factor * b[col]

    coeffs = [0.0] * n
    for i in reversed(range(n)):
        coeffs[i] = (b[i] - sum(A[i][j] * coeffs[j] for j in range(i + 1, n))) / A[i][i]

    mean = sum(ys) / len(ys)
    ss_tot = sum((y - mean) ** 2 for y in ys)
    ss_res = sum((y - sum(c * x ** i for i, c in enumerate(coeffs))) ** 2 for x, y in zip(xs, ys))
    r2 = 1 - ss_res / ss_tot if ss_tot else 1.0
    return coeffs, r2


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = (len(s) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("path", type=Path)
    args = ap.parse_args()

    rows = [r for r in load(args.path) if not r.get("error")]
    if not rows:
        print("no usable rows")
        return 1

    model = rows[0].get("model", "?")
    runs: dict[tuple[int, int], list[dict]] = defaultdict(list)
    for r in rows:
        runs[(r["max_turns"], r["rep"])].append(r)

    # max_turns is a ceiling, not the depth. A run whose model stops early, or
    # whose tool call comes back malformed, is a shallower run than its cap says.
    # Grouping by the cap mixes depths together and manufactures noise, so the
    # depth of a run is the number of model calls it actually made.
    capped = sum(1 for calls in runs.values() if len(calls) < calls[0]["max_turns"])
    if capped:
        print(f"note: {capped} of {len(runs)} runs stopped before their cap, "
              f"grouped by actual depth")

    per_depth: dict[int, list[dict]] = defaultdict(list)
    for (_cap, _rep), calls in runs.items():
        depth = len(calls)
        per_depth[depth].append({
            "input": sum(c["prompt_tokens"] for c in calls),
            "output": sum(c["completion_tokens"] for c in calls),
            "cached": sum(c["cached_tokens"] for c in calls),
            "reasoning": sum(c["reasoning_tokens"] for c in calls),
            "cost": sum(c["cost_litellm"] or 0 for c in calls),
            "calls": len(calls),
        })

    depths = sorted(per_depth)
    print(f"\nmodel   {model}")
    print(f"runs    {len(runs)}   calls {len(rows)}\n")

    print(f"{'depth':>5}  {'runs':>4}  {'input':>9}  {'output':>7}  {'cached':>7}  {'reason':>7}  {'per turn':>9}  {'cost':>10}")
    print("-" * 74)
    prev_input = 0.0
    xs, ys_in, ys_cost = [], [], []
    for d in depths:
        group = per_depth[d]
        mean_in = stats.mean(g["input"] for g in group)
        mean_out = stats.mean(g["output"] for g in group)
        mean_cache = stats.mean(g["cached"] for g in group)
        mean_reason = stats.mean(g["reasoning"] for g in group)
        mean_cost = stats.mean(g["cost"] for g in group)
        marginal = mean_in - prev_input
        prev_input = mean_in
        xs.append(float(d)); ys_in.append(mean_in); ys_cost.append(mean_cost)
        print(f"{d:>5}  {len(group):>4}  {mean_in:>9,.0f}  {mean_out:>7,.0f}  "
              f"{mean_cache:>7,.0f}  {mean_reason:>7,.0f}  {marginal:>9,.0f}  {mean_cost:>10.6f}")

    if len(depths) >= 3:
        (_, b1), r2_lin = fit(xs, ys_in, 1)
        quad, r2_quad = fit(xs, ys_in, 2)
        print("\ncumulative input tokens against loop depth")
        print(f"  linear      R2 = {r2_lin:.4f}")
        print(f"  quadratic   R2 = {r2_quad:.4f}   curvature = {quad[2]:+.1f} tokens per depth squared")
        verdict = "quadratic" if r2_quad - r2_lin > 0.01 else "linear or too few points"
        print(f"  -> {verdict}")

    all_costs = [g["cost"] for group in per_depth.values() for g in group]
    if any(all_costs):
        print(f"\ncost per run")
        print(f"  median      ${stats.median(all_costs):.6f}")
        print(f"  P95         ${percentile(all_costs, 0.95):.6f}")
        print(f"  ratio       x{percentile(all_costs, 0.95) / stats.median(all_costs):.1f}"
              if stats.median(all_costs) else "")
    else:
        print("\ncost per run: zero, this provider is local")

    deepest = per_depth[depths[-1]]
    shallow = per_depth[depths[0]]
    ratio = stats.mean(g["input"] for g in deepest) / stats.mean(g["input"] for g in shallow)
    print(f"\ndepth {depths[-1]} costs x{ratio:.1f} the input of depth {depths[0]}, "
          f"for {depths[-1] / depths[0]:.0f}x the turns")
    return 0


if __name__ == "__main__":
    sys.exit(main())
