# med-research-digest

A conversational medical-research aggregator built with the Mistral Agents SDK
and deployed as a Mistral-managed agent. It curates high-yield new
investigations for a practising physician — surgery, internal medicine,
orthopedic surgery, and broad medical knowledge — and publishes them as an RSS
feed.

## RSS feed

Subscribe in your RSS reader to:

```
https://raw.githubusercontent.com/JonatanCordon/med-research-digest/main/feed.xml
```

`feed.xml` is rewritten by the agent on every aggregation run: new items are
prepended, history is kept (capped at 200 items), and duplicate links are
dropped.

## How it works

- `main.py` defines the agent: a `build_feed_xml` custom tool that merges
  curated items into the existing RSS feed, plus two Mistral connectors run as
  the deployment (`web_search` for research, `github_app` to publish
  `feed.xml`).
- A weekly schedule starts an aggregation run: the agent searches each
  interest area for the last ~7 days, reads candidates, curates 5-15
  high-yield items, and commits the updated `feed.xml` to this repository.
- The agent is conversational: ask it to re-run the aggregation, adjust topics
  or sources, or answer research questions.

## Run locally

```bash
uv run --env-file .env agents chat
```
