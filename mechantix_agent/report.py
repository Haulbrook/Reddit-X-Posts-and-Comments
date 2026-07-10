"""Renders the run's findings into a copy-paste-friendly Markdown report."""

from datetime import datetime, timezone
from pathlib import Path


def _fmt_age(created_utc: float) -> str:
    if not created_utc:
        return "recent"
    delta = datetime.now(timezone.utc) - datetime.fromtimestamp(created_utc, tz=timezone.utc)
    hours = delta.total_seconds() / 3600
    if hours < 1:
        return f"{int(delta.total_seconds() // 60)}m ago"
    if hours < 48:
        return f"{int(hours)}h ago"
    return f"{int(hours // 24)}d ago"


def build_report(product_name, comment_drafts, post_drafts, skipped, run_notes):
    now = datetime.now(timezone.utc)
    lines = [
        f"# {product_name} engagement opportunities — {now.strftime('%Y-%m-%d %H:%M UTC')}",
        "",
        "Every draft below was written against the specific post it links to.",
        "Read the thread first, tweak anything that doesn't sound like you, then paste.",
        "",
    ]

    lines.append(f"## Comment opportunities ({len(comment_drafts)})")
    lines.append("")
    if not comment_drafts:
        lines.append("_No comment opportunities cleared the relevance bar this run._")
        lines.append("")
    for i, d in enumerate(comment_drafts, 1):
        op = d.opportunity
        title = op.title or (op.body[:90] + ("…" if len(op.body) > 90 else ""))
        lines += [
            f"### {i}. {op.community} — {title}",
            "",
            f"- **Link:** {op.url}",
            f"- **By:** {op.author} · {_fmt_age(op.created_utc)} · score {op.score} · {op.num_comments} comments",
            f"- **Relevance:** {d.relevance}/10 — {d.reason}",
            "",
            "**Ready to paste:**",
            "",
            "```text",
            d.text,
            "```",
            "",
        ]

    if post_drafts:
        lines.append(f"## Original post drafts ({len(post_drafts)})")
        lines.append("")
        for i, p in enumerate(post_drafts, 1):
            lines += [f"### {i}. {p.target}", "", f"- **Post it here:** {p.url}"]
            if p.notes:
                lines.append(f"- **Notes:** {p.notes}")
            lines.append("")
            if p.title:
                lines += ["**Title:**", "", "```text", p.title, "```", ""]
            lines += ["**Body:**", "", "```text", p.body, "```", ""]

    if skipped:
        lines.append(f"## Skipped by the relevance filter ({len(skipped)})")
        lines.append("")
        lines.append("Listed so you can spot-check the filter — no drafts were written for these.")
        lines.append("")
        for d in skipped:
            op = d.opportunity
            lines.append(f"- [{op.community}]({op.url}) ({d.relevance}/10): {d.reason}")
        lines.append("")

    if run_notes:
        lines.append("## Run notes")
        lines.append("")
        lines += [f"- {n}" for n in run_notes]
        lines.append("")

    return "\n".join(lines)


def write_report(output_dir: str, markdown: str) -> Path:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M")
    path = out / f"opportunities_{stamp}.md"
    path.write_text(markdown, encoding="utf-8")
    return path
