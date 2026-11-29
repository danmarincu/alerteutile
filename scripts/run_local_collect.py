"""Run all Bucharest urbanism scrapers locally and write a preview HTML email digest."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from collector.sources import SOURCES, collect_sources, extract_height_regime_hint  # noqa: E402
from notifier.email_renderer import build_subject, render_digest_html  # noqa: E402
from shared.models import ProjectItem  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Test Bucharest urbanism scrapers locally and render an HTML digest preview."
    )
    parser.add_argument(
        "--sources",
        nargs="*",
        choices=[s.source_id for s in SOURCES],
        help="Optional subset of source IDs to scrape.",
    )
    parser.add_argument(
        "--html-out",
        default=str(ROOT / "preview_digest.html"),
        help="Output path for rendered HTML preview (default: preview_digest.html).",
    )
    parser.add_argument(
        "--per-source",
        type=int,
        default=2,
        help="How many newest items per source to include in the preview HTML.",
    )
    args = parser.parse_args()

    collected, errors = collect_sources(source_ids=args.sources, timeout=20)

    preview_items: list[ProjectItem] = []
    for source_id, raw_items in collected.items():
        print(f"[OK] {source_id}: {len(raw_items)} items")
        for raw in raw_items[: args.per_source]:
            item = raw.to_project_item()
            item.height_regime = extract_height_regime_hint(
                f"{item.title} {item.description} {item.raw_text}"
            )
            preview_items.append(item)
            print(
                f"     - [{item.project_type}] {item.address or item.title} "
                f"({item.published_date or 'no date'})"
            )

    for source_id, err in errors.items():
        print(f"[FAIL] {source_id}: {err}", file=sys.stderr)

    if preview_items:
        subject = build_subject(preview_items, prefix="[LOCAL PREVIEW] ")
        html = render_digest_html(
            preview_items,
            subscriber_name="Dan",
            subject_prefix="[LOCAL PREVIEW] ",
        )
        out_path = Path(args.html_out)
        out_path.write_text(html, encoding="utf-8")
        print(f"\nSubject: {subject}")
        print(f"Wrote preview HTML ({len(preview_items)} items) to: {out_path}")

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
