from dataclasses import dataclass


@dataclass
class Opportunity:
    """A post found on Reddit or X that might be worth commenting on."""

    source: str        # "reddit" | "x"
    id: str            # globally unique, e.g. "reddit:t3_abc123" or "x:17123..."
    title: str
    body: str
    url: str           # direct link to the post
    author: str
    community: str     # "r/subreddit" or "X"
    created_utc: float
    score: int = 0
    num_comments: int = 0


@dataclass
class CommentDraft:
    """A Claude-evaluated opportunity with a ready-to-paste comment."""

    opportunity: Opportunity
    relevance: int         # 0-10
    should_engage: bool
    reason: str
    text: str


@dataclass
class PostDraft:
    """An original post drafted for a target community."""

    target: str    # "r/subreddit" or "X"
    url: str       # where to go post it
    title: str     # empty for X posts
    body: str
    notes: str     # posting tips (rules to check, framing advice)
