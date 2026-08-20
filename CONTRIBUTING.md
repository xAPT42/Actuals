# Contributing

Issues and pull requests are welcome.

## Before opening a pull request

- Keep the diff focused on one thing.
- Add a test when you change behaviour in `gateway/` or `measure/`.
- Run `ruff check .` and `pytest`.

## Commit messages

One line, imperative present, English, no trailing period. A body only when the
reason for the change is not obvious from the diff.

```
add signed attribution to tracestate
fix cost aggregation across nested agent calls
```

## Measurement changes

Anything that changes `measure/harness/corpus.py` invalidates every campaign
recorded before it. If you change the corpus, say so in the pull request and
note which results need rerunning.
