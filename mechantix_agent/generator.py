"""Claude-powered relevance scoring and draft writing.

One API call per candidate post returns a relevance score, an engage/skip
decision, and a ready-to-paste comment written against the specific post.
The product context lives in the (cached) system prompt, so the agent only
ever claims what config.yaml says about the product.
"""

import json
from datetime import datetime, timezone

import anthropic

from .config import Config
from .models import CommentDraft, Opportunity, PostDraft

COMMENT_SCHEMA = {
    "type": "object",
    "properties": {
        "relevance_score": {
            "type": "integer",
            "description": "0-10: how well the product genuinely solves the problem in this post. 0 = unrelated, 10 = the post is directly asking for this.",
        },
        "should_engage": {
            "type": "boolean",
            "description": "true only if a helpful comment mentioning the product would be welcome here and not read as spam",
        },
        "reason": {"type": "string", "description": "one sentence explaining the decision"},
        "comment": {
            "type": "string",
            "description": "the ready-to-paste comment; empty string when should_engage is false",
        },
    },
    "required": ["relevance_score", "should_engage", "reason", "comment"],
    "additionalProperties": False,
}

POST_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "description": "post title; empty string for an X post"},
        "body": {"type": "string", "description": "the ready-to-paste post body"},
        "notes": {"type": "string", "description": "1-3 short posting tips: rules to check, best framing, flair suggestions"},
    },
    "required": ["title", "body", "notes"],
    "additionalProperties": False,
}


def _system_prompt(cfg: Config) -> str:
    features = "\n".join(f"- {f}" for f in cfg.key_features) or "- (none listed)"
    return f"""You write social-media engagement drafts for the maker of {cfg.product_name}. \
A human reviews every draft and pastes it manually — you never post anything.

## Product (the only facts you may claim)
Name: {cfg.product_name}
URL: {cfg.product_url}
Description: {cfg.product_description}
Key features:
{features}
Target audience: {cfg.target_audience}

## Rules for comments
- Respond to the SPECIFIC post: reference a concrete detail from it so the reply could not fit any other thread.
- Lead with genuinely useful advice the poster can act on even if they never look at the product.
- Mention {cfg.product_name} at most once, casually, and only when it truly fits the poster's problem. Use this disclosure style: "{cfg.disclosure}".
- Never invent features, pricing, integrations, or results beyond the product facts above.
- Tone: {cfg.tone}.
- Keep comments under {cfg.max_comment_words} words. Plain conversational text: no headers, no bullet lists unless the post begs for them, no hashtags on Reddit, no sign-offs.
- Write like a person typing on their phone, not marketing copy. Contractions are good. Mild imperfection is good.
- If the fit is weak, the thread is hostile to promotion, or a mention would read as spam: set should_engage to false and leave the comment empty. Skipping is a good outcome.

## Rules for original posts
- Match the target community's register (you will be shown its current hot posts when available).
- Give real substance — a lesson, a question, a useful breakdown — where the product appears as honest context, not as the pitch.
- Same disclosure and no-invented-facts rules apply.
"""


class DraftGenerator:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.client = anthropic.Anthropic()
        self.system = [
            {
                "type": "text",
                "text": _system_prompt(cfg),
                "cache_control": {"type": "ephemeral"},
            }
        ]

    def _call(self, user_prompt: str, schema: dict):
        """Single structured-output request. Returns a parsed dict or None."""
        try:
            response = self.client.messages.create(
                model=self.cfg.model,
                max_tokens=4096,
                thinking={"type": "adaptive"},
                system=self.system,
                messages=[{"role": "user", "content": user_prompt}],
                output_config={"format": {"type": "json_schema", "schema": schema}},
            )
        except anthropic.RateLimitError:
            raise
        except anthropic.APIStatusError as e:
            print(f"  ! Claude API error {e.status_code}: {e.message}")
            return None
        except anthropic.APIConnectionError:
            print("  ! network error reaching the Claude API")
            return None

        if response.stop_reason == "refusal":
            print("  ! request declined by the model; skipping this item")
            return None
        text = next((b.text for b in response.content if b.type == "text"), "")
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            print("  ! could not parse model output; skipping this item")
            return None

    # ---- comment drafts -------------------------------------------------

    def draft_comment(self, op: Opportunity):
        posted = (
            datetime.fromtimestamp(op.created_utc, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            if op.created_utc
            else "recently"
        )
        platform_note = (
            "This is a Reddit thread — no hashtags, no links unless genuinely useful."
            if op.source == "reddit"
            else "This is an X post — keep the reply under 280 characters, hashtags only if natural."
        )
        prompt = f"""Evaluate this post and, if it is a genuine fit, write one ready-to-paste reply.

Platform: {op.community} ({op.source})
Author: {op.author}
Posted: {posted} | score {op.score} | {op.num_comments} comments
Title: {op.title or "(no title — X post)"}
Post body:
\"\"\"
{op.body or "(no body text)"}
\"\"\"

{platform_note}"""
        result = self._call(prompt, COMMENT_SCHEMA)
        if result is None:
            return None
        return CommentDraft(
            opportunity=op,
            relevance=int(result.get("relevance_score", 0)),
            should_engage=bool(result.get("should_engage", False)),
            reason=result.get("reason", ""),
            text=(result.get("comment") or "").strip(),
        )

    # ---- original post drafts -------------------------------------------

    def draft_reddit_post(self, subreddit: str, hot_titles: list):
        vibe = "\n".join(f"- {t}" for t in hot_titles) or "- (could not fetch — write for a general audience in this niche)"
        prompt = f"""Write one original post for r/{subreddit} that provides real value to that community, \
with {self.cfg.product_name} appearing only as honest context (e.g. "I built X and learned...").

Current hot post titles in r/{subreddit}, to match the room's register:
{vibe}

Return a title and body ready to paste into Reddit, plus brief posting notes."""
        result = self._call(prompt, POST_SCHEMA)
        if result is None:
            return None
        return PostDraft(
            target=f"r/{subreddit}",
            url=f"https://www.reddit.com/r/{subreddit}/submit",
            title=(result.get("title") or "").strip(),
            body=(result.get("body") or "").strip(),
            notes=(result.get("notes") or "").strip(),
        )

    def draft_x_post(self, theme: str):
        prompt = f"""Write one original X post (under 280 characters) on this angle:
"{theme}"

It should feel like a real person sharing something, not an ad. Return an empty title, the post text as body, and brief posting notes."""
        result = self._call(prompt, POST_SCHEMA)
        if result is None:
            return None
        return PostDraft(
            target="X",
            url="https://x.com/compose/post",
            title="",
            body=(result.get("body") or "").strip(),
            notes=(result.get("notes") or "").strip(),
        )
