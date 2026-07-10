"""Read-only X (Twitter) search via the official v2 recent-search API.

Requires the X_BEARER_TOKEN environment variable (an X API plan with search
access). Without it, X search is skipped and the run continues Reddit-only.
"""

import os
import time

import requests

from ..models import Opportunity

API_URL = "https://api.x.com/2/tweets/search/recent"


def search(queries, max_results=25, pause=1.0, log=print):
    token = os.environ.get("X_BEARER_TOKEN", "").strip()
    if not token:
        log("  x: skipped (set X_BEARER_TOKEN to enable X search)")
        return []

    headers = {"Authorization": f"Bearer {token}"}
    found = {}
    for query in queries:
        params = {
            "query": f"({query}) -is:retweet lang:en",
            "max_results": max(10, min(int(max_results), 100)),
            "tweet.fields": "public_metrics,created_at,author_id",
            "expansions": "author_id",
            "user.fields": "username",
        }
        try:
            resp = requests.get(API_URL, headers=headers, params=params, timeout=30)
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as e:
            log(f"  ! x search failed ({query!r}): {e}")
            time.sleep(pause)
            continue

        users = {u["id"]: u.get("username", "") for u in (data.get("includes") or {}).get("users", [])}
        fresh = 0
        for tweet in data.get("data") or []:
            username = users.get(tweet.get("author_id", ""), "i")
            metrics = tweet.get("public_metrics") or {}
            op = Opportunity(
                source="x",
                id=f"x:{tweet['id']}",
                title="",
                body=(tweet.get("text") or "").strip(),
                url=f"https://x.com/{username}/status/{tweet['id']}",
                author=f"@{username}",
                community="X",
                created_utc=0.0,
                score=int(metrics.get("like_count", 0)),
                num_comments=int(metrics.get("reply_count", 0)),
            )
            if op.id not in found:
                found[op.id] = op
                fresh += 1
        log(f"  x: {query!r} -> {fresh} new")
        time.sleep(pause)
    return list(found.values())
