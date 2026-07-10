# Mechantix Social Agent

Searches Reddit and X for opportune moments to comment on / market Mechantix, then generates
copy-paste-ready drafts. **It never posts anything itself** — every draft is written for a human
to review, tweak, and paste manually, so there's nothing for bot detection to flag and you stay
in control of your voice.

## What a run produces

A Markdown report in `output/` containing:

- **Comment opportunities** — direct links to fresh Reddit/X posts where Mechantix is genuinely
  relevant, each with a relevance score, a one-line "why this fits," and a ready-to-paste reply
  written against that specific post.
- **Original post drafts** — posts written for your target subreddits (the agent reads each
  subreddit's current hot posts first so the draft matches the room) and standalone X posts.
- **Skipped candidates** — posts the relevance filter rejected, listed so you can sanity-check it.

Runs remember what they've already surfaced (`state/seen_posts.json`), so scheduling the agent
daily only shows you new opportunities.

## Setup

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...        # required for draft generation
export X_BEARER_TOKEN=...                  # optional: enables X search (needs an X API plan)
```

Reddit search needs **no credentials** — it uses Reddit's public read-only JSON endpoints.

Then **edit `config.yaml`**. The important part is the `product` section: the agent only ever
claims what you write there, and the search queries / relevance scoring are driven by it. The
file ships with `REPLACE ME` placeholders and the agent refuses to generate drafts until they're
filled in (searching still works via `--dry-run`).

## Usage

```bash
python -m mechantix_agent                   # full run: comment drafts + original post drafts
python -m mechantix_agent --mode comments   # only find posts + draft replies
python -m mechantix_agent --mode posts      # only draft original posts
python -m mechantix_agent --dry-run         # test your searches; lists candidates, no API calls
```

### Suggested daily schedule (cron)

```cron
0 8 * * * cd /path/to/Reddit-X-Posts-and-Comments && /usr/bin/python3 -m mechantix_agent >> agent.log 2>&1
```

Each morning you get a fresh report; work through it over coffee.

## Tuning

| Config knob | What it does |
| --- | --- |
| `search.queries` | The phrases to hunt for. Pain-point questions ("how do you track X") beat product-category terms. |
| `search.subreddits` | Communities searched directly (plus site-wide search if `search_all_reddit: true`). |
| `search.time_window` | `hour` / `day` / `week` / `month`. Fresher posts = better comment visibility. |
| `generation.min_relevance` | 0–10 bar a post must clear to get a draft. Raise it if the report has weak fits. |
| `generation.max_candidates_per_run` | Cost control: max posts sent to Claude per run. |
| `engagement.*` | Tone, disclosure phrasing, and comment length cap. |

## Playing it smart (so accounts don't get banned)

The whole point of the human-paste workflow is that your comments come from a real account with
a real voice. Protect that:

- **Read the thread before pasting.** The draft is written from the post text; a top comment may
  already say the same thing.
- **Keep the disclosure.** "I built a tool for this" comments survive; stealth promotion gets
  reported, removed, and banned. The generator includes it by default — don't strip it.
- **Respect each subreddit's self-promotion rules** (many enforce ~10% promo or ban links
  entirely). The report's post drafts include rule-check notes.
- **Don't paste every draft.** Skipping is a good outcome; the filter errs toward giving you
  options. Quality of engagement beats volume every time.
- **Space it out.** A handful of genuinely helpful comments a day builds reputation; twenty in an
  hour looks like what it is.

## How it works

```
config.yaml ──> search Reddit (public JSON) + X (API v2)
                     │
                     ▼
          dedupe vs state/seen_posts.json, keep newest N
                     │
                     ▼
        Claude (claude-opus-4-8) scores relevance and writes
        a post-specific draft (structured JSON output)
                     │
                     ▼
        output/opportunities_<timestamp>.md  ← you review & paste
```

Source layout:

- `mechantix_agent/sources/reddit.py` — read-only Reddit search + hot-post fetch
- `mechantix_agent/sources/x.py` — X v2 recent search (skipped without `X_BEARER_TOKEN`)
- `mechantix_agent/generator.py` — Claude prompts, schemas, relevance gate
- `mechantix_agent/report.py` — Markdown report
- `mechantix_agent/state.py` — seen-post memory
- `mechantix_agent/__main__.py` — CLI
