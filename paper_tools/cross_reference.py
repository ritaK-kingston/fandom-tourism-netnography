#!/usr/bin/env python3
"""
Cross-reference quotes between the paper's findings section and an
appendix table to ensure consistency.

Extracts quoted text from the findings section of a Word document and
checks that each quote also appears in a companion appendix document's
table.  Reports any missing quotes.

Usage
-----
    python -m paper_tools.cross_reference \\
        --paper   "path/to/paper.docx" \\
        --appendix "path/to/appendix.docx"
"""

from __future__ import annotations

import argparse
import re
import sys

from docx import Document


def extract_findings_text(paper: Document) -> str:
    """Return the concatenated text of paragraphs between the Findings and
    Conclusion headings."""
    start = end = None
    for i, p in enumerate(paper.paragraphs):
        t = p.text.strip()
        if "Findings" in t and "Analysis" in t and start is None:
            start = i
        if "Conclusion" in t and start is not None:
            end = i
            break

    if start is None or end is None:
        print("WARNING: Could not locate Findings/Conclusion headings.")
        return ""

    lines = []
    for i in range(start, end):
        t = paper.paragraphs[i].text.strip()
        if t:
            lines.append(t)
    return "\n".join(lines)


def extract_quotes(text: str) -> list[str]:
    """Pull all quoted strings (curly or straight quotes, >= 20 chars)."""
    quotes = re.findall(r"\u201c([^\u201d]+)\u201d", text)
    quotes += re.findall(r'"([^"]{20,})"', text)
    return quotes


def extract_table_texts(appendix: Document) -> list[str]:
    """Gather all quote-cell texts from the first table in the appendix."""
    if not appendix.tables:
        print("WARNING: No tables found in appendix document.")
        return []
    table = appendix.tables[0]
    texts = []
    for row in table.rows:
        cell_text = row.cells[1].text.strip() if len(row.cells) > 1 else ""
        if cell_text and len(cell_text) > 20:
            texts.append(cell_text)
    return texts


def cross_reference(paper_path: str, appendix_path: str) -> None:
    paper = Document(paper_path)
    appendix = Document(appendix_path)

    findings_text = extract_findings_text(paper)
    quotes = extract_quotes(findings_text)
    table_texts = extract_table_texts(appendix)

    missing = []
    for idx, q in enumerate(quotes):
        q_prefix = q[:50]
        found = any(
            q_prefix[:30] in tt or tt[:30] in q
            for tt in table_texts
        )
        if not found:
            missing.append((idx + 1, q))

    print(f"Quotes found in paper:    {len(quotes)}")
    print(f"Rows in appendix table:   {len(table_texts)}")
    print(f"Missing from appendix:    {len(missing)}")

    if missing:
        print("\n=== MISSING QUOTES ===")
        for num, q in missing:
            print(f"\n  Q{num}: {q[:200]}...")


def main():
    parser = argparse.ArgumentParser(
        description="Cross-reference paper quotes against appendix table",
    )
    parser.add_argument("--paper", required=True, help="path to paper .docx")
    parser.add_argument("--appendix", required=True, help="path to appendix .docx")
    args = parser.parse_args()
    cross_reference(args.paper, args.appendix)


if __name__ == "__main__":
    main()
