import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class Config:
    raw: dict

    # product
    product_name: str = ""
    product_url: str = ""
    product_description: str = ""
    key_features: list = field(default_factory=list)
    target_audience: str = ""

    # search
    queries: list = field(default_factory=list)
    subreddits: list = field(default_factory=list)
    search_all_reddit: bool = True
    time_window: str = "week"
    results_per_query: int = 25
    request_pause: float = 2.0
    x_queries: list = field(default_factory=list)

    # post targets
    post_subreddits: list = field(default_factory=list)
    x_themes: list = field(default_factory=list)

    # engagement
    tone: str = "friendly and plainspoken"
    disclosure: str = "I built a tool for this"
    max_comment_words: int = 120

    # generation
    model: str = "claude-opus-4-8"
    max_candidates_per_run: int = 15
    min_relevance: int = 6

    # output
    output_dir: str = "output"
    state_file: str = "state/seen_posts.json"


def load_config(path: str) -> Config:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}

    product = data.get("product", {})
    search = data.get("search", {})
    targets = data.get("post_targets", {})
    engagement = data.get("engagement", {})
    generation = data.get("generation", {})

    return Config(
        raw=data,
        product_name=product.get("name", "Mechantix"),
        product_url=product.get("url", ""),
        product_description=product.get("description", ""),
        key_features=product.get("key_features", []) or [],
        target_audience=product.get("target_audience", ""),
        queries=[q for q in (search.get("queries") or []) if q],
        subreddits=[s.strip().removeprefix("r/") for s in (search.get("subreddits") or []) if s],
        search_all_reddit=bool(search.get("search_all_reddit", True)),
        time_window=search.get("time_window", "week"),
        results_per_query=int(search.get("results_per_query", 25)),
        request_pause=float(search.get("request_pause", 2.0)),
        x_queries=[q for q in (search.get("x_queries") or []) if q],
        post_subreddits=[s.strip().removeprefix("r/") for s in (targets.get("subreddits") or []) if s],
        x_themes=[t for t in (targets.get("x_themes") or []) if t],
        tone=engagement.get("tone", Config.tone),
        disclosure=engagement.get("disclosure", Config.disclosure),
        max_comment_words=int(engagement.get("max_comment_words", 120)),
        model=generation.get("model", "claude-opus-4-8"),
        max_candidates_per_run=int(generation.get("max_candidates_per_run", 15)),
        min_relevance=int(generation.get("min_relevance", 6)),
        output_dir=data.get("output_dir", "output"),
        state_file=data.get("state_file", "state/seen_posts.json"),
    )


def validate_for_generation(cfg: Config) -> list:
    """Return a list of human-readable problems that block a real (non-dry) run."""
    problems = []
    placeholder_fields = {
        "product.description": cfg.product_description,
        "product.url": cfg.product_url,
        "product.target_audience": cfg.target_audience,
        "product.key_features": " ".join(cfg.key_features),
        "search.queries": " ".join(cfg.queries),
    }
    for name, value in placeholder_fields.items():
        if "REPLACE" in value.upper().replace("-", " ").replace("_", " "):
            problems.append(f"config field `{name}` still contains placeholder text — edit config.yaml")
    if not cfg.queries:
        problems.append("search.queries is empty — add at least one search phrase")
    return problems


def die(msg: str) -> None:
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)
