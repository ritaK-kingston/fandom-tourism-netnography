"""Render output/accepted/posts_merged_translated.jsonl as a single reviewable PDF.

Layout:
  Cover page  -> Title + corpus stats
  TOC         -> 32 entries, one per post
  Post pages  -> Header (fandom / language / words / provenance / URL)
                 + English text (always; for English posts this *is* the original)
                 + Original-language text below (only if non-English)
"""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


UNICODE_FONT_PATH = "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"
UNICODE_FONT = "ArialUnicode"


def register_fonts() -> None:
    pdfmetrics.registerFont(TTFont(UNICODE_FONT, UNICODE_FONT_PATH))


def build_styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()["Normal"]
    body = ParagraphStyle(
        "Body",
        parent=base,
        fontName=UNICODE_FONT,
        fontSize=10,
        leading=14,
        alignment=TA_LEFT,
        spaceAfter=6,
    )
    return {
        "title": ParagraphStyle(
            "Title", parent=body, fontSize=24, leading=28, spaceAfter=24
        ),
        "subtitle": ParagraphStyle(
            "Subtitle", parent=body, fontSize=14, leading=18, spaceAfter=12,
            textColor=colors.HexColor("#444444"),
        ),
        "h1": ParagraphStyle(
            "H1", parent=body, fontSize=16, leading=20, spaceBefore=4,
            spaceAfter=10, textColor=colors.HexColor("#1A3D7C"),
        ),
        "h2": ParagraphStyle(
            "H2", parent=body, fontSize=12, leading=16, spaceBefore=12,
            spaceAfter=6, textColor=colors.HexColor("#1A3D7C"),
        ),
        "meta": ParagraphStyle(
            "Meta", parent=body, fontSize=9, leading=12,
            textColor=colors.HexColor("#555555"), spaceAfter=2,
        ),
        "body": body,
        "small": ParagraphStyle(
            "Small", parent=body, fontSize=8, leading=11,
            textColor=colors.HexColor("#555555"),
        ),
        "toc": ParagraphStyle(
            "TOC", parent=body, fontSize=10, leading=14, spaceAfter=2,
        ),
    }


def safe(text: str) -> str:
    """Escape for ReportLab Paragraph and normalise paragraph breaks."""
    text = html.escape(text or "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # ReportLab treats <br/> as a line break inside one paragraph.
    return text.replace("\n", "<br/>")


def paragraphs_from(text: str, style: ParagraphStyle) -> list:
    """Split on blank lines so the PDF gets real paragraph breaks."""
    text = (text or "").strip()
    if not text:
        return []
    chunks = [c.strip() for c in text.split("\n\n") if c.strip()]
    return [Paragraph(safe(c), style) for c in chunks]


def post_title(post: dict, idx: int) -> str:
    fandom = post.get("detected_fandom") or post.get("fandom_hint") or "—"
    title = (post.get("title") or "").strip()
    if not title:
        # For YT we always have a title; for blogs we sometimes don't.
        # Synthesise something readable.
        title = f"{fandom.replace('_', ' ').title()} — {post.get('domain', '?')}"
    return f"#{idx:02d} · {title}"


def render(input_path: Path, output_path: Path) -> None:
    posts = [
        json.loads(line)
        for line in input_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    register_fonts()
    styles = build_styles()

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
        title="Fan Tourism Narrative Corpus",
        author="narrative_pipeline",
    )

    story: list = []

    # ── Cover ──────────────────────────────────────────────────────────
    story.append(Paragraph("Fan Tourism Narrative Corpus", styles["title"]))
    story.append(Paragraph(
        f"{len(posts)} posts — fan-pilgrimage travel narratives from blogs and"
        " forums, harvested for interpretive netnography.", styles["subtitle"],
    ))

    by_lang: dict[str, int] = {}
    by_fandom: dict[str, int] = {}
    total_words = 0
    for p in posts:
        by_lang[p.get("language", "?")] = by_lang.get(p.get("language", "?"), 0) + 1
        f = p.get("detected_fandom") or p.get("fandom_hint") or "?"
        by_fandom[f] = by_fandom.get(f, 0) + 1
        total_words += int(p.get("word_count", 0) or 0)

    stat_rows = [
        ["Posts", str(len(posts))],
        ["Total words (raw)", f"{total_words:,}"],
        ["Languages", ", ".join(f"{k}={v}" for k, v in sorted(by_lang.items()))],
        ["Fandoms", ", ".join(f"{k.replace('_', ' ')} ({v})"
                              for k, v in sorted(by_fandom.items(),
                                                 key=lambda kv: -kv[1]))],
        ["Source file", str(input_path)],
    ]
    t = Table(stat_rows, colWidths=[4 * cm, 12 * cm])
    t.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), UNICODE_FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#1A3D7C")),
        ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#dddddd")),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(t)

    story.append(PageBreak())

    # ── Table of contents ─────────────────────────────────────────────
    story.append(Paragraph("Contents", styles["h1"]))
    for i, p in enumerate(posts, 1):
        fandom = (p.get("detected_fandom") or p.get("fandom_hint") or "—").replace("_", " ")
        lang = p.get("language", "?")
        wc = p.get("word_count", 0)
        domain = p.get("domain", "?")
        yt_badge = ""
        if p.get("source") == "youtube" or domain == "youtube.com":
            cap = p.get("caption_source", "?")
            yt_badge = f" &nbsp;·&nbsp; <b>[YT/{html.escape(cap)}]</b>"
        story.append(Paragraph(
            f"#{i:02d} &nbsp;·&nbsp; [{lang}] &nbsp; <b>{html.escape(fandom)}</b> "
            f"&nbsp;·&nbsp; {wc:,} words &nbsp;·&nbsp; {html.escape(domain)}{yt_badge}",
            styles["toc"],
        ))
    story.append(PageBreak())

    # ── One section per post ──────────────────────────────────────────
    for i, p in enumerate(posts, 1):
        story.append(Paragraph(safe(post_title(p, i)), styles["h1"]))

        meta_rows = [
            ["Fandom", (p.get("detected_fandom") or p.get("fandom_hint") or "—").replace("_", " ")],
            ["Language", p.get("language", "?")],
            ["Word count", f"{p.get('word_count', 0):,}"],
            ["Domain", p.get("domain", "?")],
            ["URL", p.get("url", "")],
            ["Provenance", p.get("provenance", "?")],
        ]
        # YouTube-specific extras — surfaced for transcript-evaluation purposes
        is_yt = p.get("source") == "youtube" or p.get("domain") == "youtube.com"
        if is_yt:
            dur_s = p.get("duration_s")
            dur_txt = f"{dur_s // 60:d}m {dur_s % 60:02d}s" if isinstance(dur_s, int) and dur_s else "?"
            views = p.get("view_count")
            views_txt = f"{views:,}" if isinstance(views, int) else "?"
            pub = p.get("publish_date") or ""
            if isinstance(pub, str) and len(pub) == 8 and pub.isdigit():
                pub = f"{pub[:4]}-{pub[4:6]}-{pub[6:]}"
            meta_rows.extend([
                ["Channel", p.get("channel") or p.get("author", "?")],
                ["Duration", dur_txt],
                ["Views", views_txt],
                ["Published", pub],
                ["Caption source", p.get("caption_source", "?")],
                ["Video ID", p.get("video_id", "?")],
            ])
        meta_rows.append(["Harvested at", p.get("harvested_at", "")])
        mt = Table(meta_rows, colWidths=[3 * cm, 13 * cm])
        mt.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (-1, -1), UNICODE_FONT),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#1A3D7C")),
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f4f6fa")),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(mt)
        story.append(Spacer(1, 0.4 * cm))

        # English text (= text_en if translated, otherwise text for en posts)
        en_text = p.get("text_en") or p.get("text") or ""
        is_translated = bool(p.get("translated")) or (p.get("language") != "en")

        story.append(Paragraph(
            "English text" if is_translated else "Text",
            styles["h2"],
        ))
        story.extend(paragraphs_from(en_text, styles["body"]))

        # Original-language text for non-English posts
        if p.get("language") != "en" and p.get("text"):
            story.append(Spacer(1, 0.3 * cm))
            story.append(Paragraph(
                f"Original ({p.get('language')})", styles["h2"],
            ))
            story.extend(paragraphs_from(p["text"], styles["body"]))

        story.append(PageBreak())

    doc.build(story)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--input",
        default="output/accepted/posts_merged_translated.jsonl",
        help="JSONL with merged + translated posts.",
    )
    parser.add_argument(
        "--output",
        default="output/posts_merged_translated.pdf",
        help="Path of the PDF to write.",
    )
    args = parser.parse_args()

    in_path = Path(args.input)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    render(in_path, out_path)
    print(f"✓ Wrote {out_path}  ({out_path.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
