"""CLI entry point.

Usage:
    python -m mechantix_agent                      # comments + posts
    python -m mechantix_agent --mode comments      # only comment opportunities
    python -m mechantix_agent --mode posts         # only original post drafts
    python -m mechantix_agent --dry-run            # search + list candidates, no API calls
"""

import argparse
import os
import sys
import time

from .config import die, load_config, validate_for_generation
from .report import build_report, write_report
from .sources import reddit as reddit_source
from .sources import x as x_source
from .state import SeenState


def gather_candidates(cfg, state, run_notes):
    print("Searching Reddit...")
    candidates = reddit_source.search(
        queries=cfg.queries,
        subreddits=cfg.subreddits,
        search_all_reddit=cfg.search_all_reddit,
        time_window=cfg.time_window,
        limit=cfg.results_per_query,
        pause=cfg.request_pause,
    )
    print("Searching X...")
    candidates += x_source.search(cfg.x_queries, max_results=cfg.results_per_query)
    if not os.environ.get("X_BEARER_TOKEN"):
        run_notes.append("X search skipped — set the X_BEARER_TOKEN environment variable to enable it.")

    fresh = [op for op in candidates if not state.is_seen(op.id)]
    already_seen = len(candidates) - len(fresh)
    if already_seen:
        run_notes.append(f"{already_seen} result(s) were already surfaced in earlier runs and were skipped.")

    # Newest first; the cap keeps API cost predictable.
    fresh.sort(key=lambda op: op.created_utc, reverse=True)
    if len(fresh) > cfg.max_candidates_per_run:
        run_notes.append(
            f"{len(fresh)} new candidates found; evaluating the {cfg.max_candidates_per_run} newest "
            "(raise generation.max_candidates_per_run to evaluate more)."
        )
        fresh = fresh[: cfg.max_candidates_per_run]
    return fresh


def run(args):
    cfg = load_config(args.config)
    state = SeenState(cfg.state_file)
    run_notes = []

    do_comments = args.mode in ("comments", "all")
    do_posts = args.mode in ("posts", "all")

    candidates = gather_candidates(cfg, state, run_notes) if do_comments else []

    if args.dry_run:
        print(f"\nDry run — {len(candidates)} new candidate(s), no drafts generated:")
        for op in candidates:
            print(f"  [{op.community}] {op.title or op.body[:80]}")
            print(f"      {op.url}")
        for note in run_notes:
            print(f"  note: {note}")
        return

    problems = validate_for_generation(cfg)
    if problems:
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        die("config.yaml isn't filled in yet (see problems above). "
            "Run with --dry-run to test searching in the meantime.")
    if not os.environ.get("ANTHROPIC_API_KEY"):
        run_notes.append("ANTHROPIC_API_KEY not set in the environment — relying on SDK credential resolution.")

    # Import here so --dry-run works without the anthropic package/API key.
    import anthropic

    from .generator import DraftGenerator

    gen = DraftGenerator(cfg)
    accepted, skipped = [], []

    if do_comments and candidates:
        print(f"\nEvaluating {len(candidates)} candidate(s) and drafting comments...")
        for op in candidates:
            label = op.title or op.body[:60]
            print(f"  -> [{op.community}] {label[:80]}")
            try:
                draft = gen.draft_comment(op)
            except anthropic.RateLimitError:
                print("  ! rate limited — waiting 60s and retrying once")
                time.sleep(60)
                try:
                    draft = gen.draft_comment(op)
                except anthropic.RateLimitError:
                    run_notes.append("Stopped early: Claude API rate limit hit twice in a row.")
                    break
            state.mark(op.id)
            if draft is None:
                continue
            if draft.should_engage and draft.relevance >= cfg.min_relevance and draft.text:
                accepted.append(draft)
            else:
                skipped.append(draft)

    post_drafts = []
    if do_posts:
        print("\nDrafting original posts...")
        for sub in cfg.post_subreddits:
            print(f"  -> r/{sub}")
            hot = reddit_source.hot_posts(sub, limit=10)
            time.sleep(cfg.request_pause)
            draft = gen.draft_reddit_post(sub, [op.title for op in hot])
            if draft:
                post_drafts.append(draft)
        for theme in cfg.x_themes:
            print(f"  -> X theme: {theme[:60]}")
            draft = gen.draft_x_post(theme)
            if draft:
                post_drafts.append(draft)

    accepted.sort(key=lambda d: d.relevance, reverse=True)
    markdown = build_report(cfg.product_name, accepted, post_drafts, skipped, run_notes)
    path = write_report(cfg.output_dir, markdown)
    state.save()

    print(f"\nDone: {len(accepted)} comment draft(s), {len(post_drafts)} post draft(s), "
          f"{len(skipped)} candidate(s) filtered out.")
    print(f"Report: {path}")


def main():
    parser = argparse.ArgumentParser(
        prog="mechantix_agent",
        description="Find Reddit/X marketing opportunities and generate copy-paste-ready drafts.",
    )
    parser.add_argument("--config", default="config.yaml", help="path to config file (default: config.yaml)")
    parser.add_argument("--mode", choices=["comments", "posts", "all"], default="all",
                        help="comments = reply drafts for found posts; posts = original post drafts (default: all)")
    parser.add_argument("--dry-run", action="store_true",
                        help="search and list candidates without calling the Claude API")
    run(parser.parse_args())


if __name__ == "__main__":
    main()
