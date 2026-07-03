"""Export generated posts to a PDF report - handy for sharing outside the
dashboard (attach to an email, drop in a deck).

Run:
    python -m pipeline.export_pdf                          # writes generated_posts.pdf, all posts
    python -m pipeline.export_pdf --status published        # only published posts
    python -m pipeline.export_pdf --out review.pdf --book great-canadian-entrepreneur
"""

import argparse
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

from pipeline.db import get_db

PLATFORM_LABELS = {"linkedin": "LinkedIn", "x": "X", "instagram": "Instagram"}


def build_pdf(out_path: str, status: str = None, book_slug: str = None) -> int:
    db = get_db()
    posts = db.list_posts(limit=1000)
    if status:
        posts = [p for p in posts if p["status"] == status]
    if book_slug:
        posts = [p for p in posts if p["book_slug"] == book_slug]
    posts.sort(key=lambda p: (p["book_title"], p["generated_at"]))
    metrics = db.latest_metrics()

    styles = getSampleStyleSheet()
    book_style = ParagraphStyle("Book", parent=styles["Heading1"], spaceBefore=18)
    meta_style = ParagraphStyle("Meta", parent=styles["Normal"], textColor="#555555", fontSize=9)
    body_style = ParagraphStyle("Body", parent=styles["Normal"], spaceBefore=6, spaceAfter=6, leading=14)

    story = [Paragraph("Generated Social Media Posts", styles["Title"]), Spacer(1, 12)]

    if not posts:
        story.append(Paragraph("No posts match this filter.", body_style))

    current_book = None
    for p in posts:
        if p["book_title"] != current_book:
            current_book = p["book_title"]
            story.append(Paragraph(escape(current_book), book_style))

        m = metrics.get(p["id"], {})
        platform = PLATFORM_LABELS.get(p["platform"], p["platform"])
        header = (
            f"<b>{escape(platform)}</b> &nbsp;|&nbsp; #{p['id']} &nbsp;|&nbsp; "
            f"{escape(p['status'])} &nbsp;|&nbsp; {escape(p['generated_at'][:16])}"
        )
        if m:
            header += (
                f" &nbsp;|&nbsp; {m.get('impressions', 0)} impressions, "
                f"{m.get('engagement_rate', 0)}% engagement"
            )
        story.append(Paragraph(header, meta_style))

        body_text = escape(p["body"]).replace("\n", "<br/>")
        story.append(Paragraph(body_text, body_style))

        if p.get("cta_link"):
            story.append(Paragraph(f"CTA: {escape(p['cta_link'])}", meta_style))

        story.append(HRFlowable(width="100%", color="#dddddd", spaceBefore=6, spaceAfter=12))

    doc = SimpleDocTemplate(out_path, pagesize=letter, topMargin=0.75 * inch, bottomMargin=0.75 * inch)
    doc.build(story)
    return len(posts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Export generated posts to a PDF")
    parser.add_argument("--out", default="generated_posts.pdf")
    parser.add_argument("--status", choices=["draft", "published"], default=None)
    parser.add_argument("--book", dest="book_slug", default=None, help="Filter to one book's slug")
    args = parser.parse_args()
    count = build_pdf(args.out, status=args.status, book_slug=args.book_slug)
    print(f"Wrote {count} posts to {args.out}")
