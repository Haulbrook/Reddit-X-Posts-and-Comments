"""Read-only Reddit search via the public JSON endpoints (no credentials needed)."""

import time

import requests

from ..models import Opportunity

USER_AGENT = "mechantix-opportunity-finder/1.0 (research tool; all posting is done manually by a human)"
BASE = "https://www.reddit.com"


def _get(url: str, params: dict) -> dict:
    resp = requests.get(url, headers={"User-Agent": USER_AGENT}, params=params, timeout=30)
    resp.raise_for_status()
    return resp.json()


def _to_opportunity(child: dict) -> Opportunity:
    d = child["data"]
    return Opportunity(
        source="reddit",
        id=f"reddit:{d['name']}",
        title=d.get("title", ""),
        body=(d.get("selftext") or "").strip()[:4000],
        url=f"{BASE}{d.get('permalink', '')}",
        author=f"u/{d.get('author', '[deleted]')}",
        community=f"r/{d.get('subreddit', '')}",
        created_utc=float(d.get("created_utc", 0.0)),
        score=int(d.get("score", 0)),
        num_comments=int(d.get("num_comments", 0)),
    )


def search(queries, subreddits, search_all_reddit=True, time_window="week",
           limit=25, pause=2.0, log=print):
    """Run every query site-wide and/or inside each subreddit. Returns deduped Opportunities."""
    found = {}
    targets = ([None] if search_all_reddit else []) + list(subreddits)
    for query in queries:
        for sub in targets:
            if sub:
                url = f"{BASE}/r/{sub}/search.json"
                params = {"q": query, "restrict_sr": 1, "sort": "new", "t": time_window, "limit": limit}
                where = f"r/{sub}"
            else:
                url = f"{BASE}/search.json"
                params = {"q": query, "sort": "new", "t": time_window, "limit": limit}
                where = "all of Reddit"
            try:
                data = _get(url, params)
            except requests.RequestException as e:
                log(f"  ! reddit search failed ({where}, {query!r}): {e}")
                time.sleep(pause)
                continue
            children = (data.get("data") or {}).get("children") or []
            fresh = 0
            for child in children:
                if child.get("kind") != "t3":
                    continue
                op = _to_opportunity(child)
                if op.id not in found:
                    found[op.id] = op
                    fresh += 1
            log(f"  reddit: {where} / {query!r} -> {fresh} new")
            time.sleep(pause)
    return list(found.values())


def hot_posts(subreddit, limit=10, log=print):
    """Fetch the subreddit's current hot posts (used to match tone in original-post drafts)."""
    try:
        data = _get(f"{BASE}/r/{subreddit}/hot.json", {"limit": limit})
    except requests.RequestException as e:
        log(f"  ! could not fetch hot posts for r/{subreddit}: {e}")
        return []
    children = (data.get("data") or {}).get("children") or []
    return [_to_opportunity(c) for c in children if c.get("kind") == "t3"]
