"""Book ingestion: parse a source file, chunk it, tag each chunk by
content_type, and store it in the `chunks` table for a book.

Run directly:
    python pipeline/ingest.py                    # ingest every voices/*.yaml
    python pipeline/ingest.py --voice voices/startup_funding_handbook.yaml
    python pipeline/ingest.py --voice voices/startup_funding_handbook.yaml --force
"""

import argparse
import re
from pathlib import Path

import yaml

import config
from pipeline.db import get_db

CONTENT_TYPES = ["insight", "story", "data_point", "tactical_advice", "resource_reference", "quote"]

CHAPTER_RE = re.compile(r"^(chapter\s+\d+|#{1,3}\s)", re.IGNORECASE)

TARGET_WORDS_MIN = 50
TARGET_WORDS_MAX = 180


def read_source(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        return "\n\n".join(page.extract_text() or "" for page in reader.pages)
    if suffix == ".docx":
        import docx

        d = docx.Document(str(path))
        return "\n\n".join(p.text for p in d.paragraphs)
    return path.read_text(encoding="utf-8")


def split_into_paragraphs(text):
    return [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]


def group_into_chunks(paragraphs):
    """Group paragraphs into ~50-180 word chunks. A new chunk always starts
    at a detected chapter heading; paragraphs are never split across chunks.
    """
    chunks = []
    current_chapter = ""
    buffer = []
    buffer_words = 0

    def flush():
        nonlocal buffer, buffer_words
        if buffer:
            chunks.append({"chapter": current_chapter, "text": "\n\n".join(buffer)})
        buffer = []
        buffer_words = 0

    for para in paragraphs:
        if CHAPTER_RE.match(para):
            flush()
            current_chapter = para.lstrip("#").strip()
            continue
        words = len(para.split())
        if buffer_words + words > TARGET_WORDS_MAX and buffer:
            flush()
        buffer.append(para)
        buffer_words += words
        if buffer_words >= TARGET_WORDS_MIN:
            flush()
    flush()
    return [c for c in chunks if len(c["text"].split()) >= 20]


def guess_content_type_heuristic(text: str) -> str:
    t = text.lower()
    scores = {ct: 0 for ct in CONTENT_TYPES}
    if re.search(r"\d+(\.\d+)?%|\$\d|\b\d+x\b|\b(19|20)\d{2}\b", text):
        scores["data_point"] += 2
    if re.search(r"\b(tool|resource|template|checklist|contact|download|list of)\b", t):
        scores["resource_reference"] += 2
    if re.search(r"\b(should|must|never|always|build|run|ask|step|before you|do not|start by)\b", t):
        scores["tactical_advice"] += 2
    if re.search(r"\bsaid\b|\"[^\"]+\"|knew that you don't", t):
        scores["quote"] += 2
    if re.search(r"\b(founder|she|he|his|her|acquisition|laid off|shut down|pivot)\b", t):
        scores["story"] += 2
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "insight"


def guess_content_type_llm(text: str) -> str:
    """Optional higher-quality tagging via Claude, used only when
    ANTHROPIC_API_KEY is configured. Falls back to the heuristic on any
    error so ingestion never hard-fails on a flaky API call.
    """
    try:
        import anthropic

        client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        resp = client.messages.create(
            model="claude-sonnet-4-5",
            max_tokens=10,
            messages=[
                {
                    "role": "user",
                    "content": (
                        "Classify this book passage into exactly one label from: "
                        f"{', '.join(CONTENT_TYPES)}. Reply with only the label.\n\n{text}"
                    ),
                }
            ],
        )
        label = resp.content[0].text.strip().lower()
        return label if label in CONTENT_TYPES else guess_content_type_heuristic(text)
    except Exception:
        return guess_content_type_heuristic(text)


def ingest_book(voice_path: Path, force: bool = False) -> int:
    voice = yaml.safe_load(voice_path.read_text())
    book_file = config.ROOT_DIR / voice["book_file"]
    text = read_source(book_file)
    paragraphs = split_into_paragraphs(text)
    # Drop the title line and the "[PLACEHOLDER MANUSCRIPT...]" boilerplate
    # note that ships in the sample books - neither is real book content.
    paragraphs = [
        p for p in paragraphs if "[PLACEHOLDER" not in p.upper() and p.strip() != voice["title"]
    ]
    raw_chunks = group_into_chunks(paragraphs)

    db = get_db()
    book = db.get_or_create_book(voice["slug"], voice["title"], voice.get("base_url", ""))

    existing = db.count_chunks(book["id"])
    if existing > 0:
        if not force:
            print(f"'{book['title']}' already has chunks - skipping (use --force to re-ingest)")
            return 0
        db.delete_chunks(book["id"])

    tag_fn = guess_content_type_llm if config.ANTHROPIC_API_KEY else guess_content_type_heuristic

    chunk_rows = [
        {
            "chapter": c["chapter"],
            "position": i,
            "content_type": tag_fn(c["text"]),
            "text": c["text"],
        }
        for i, c in enumerate(raw_chunks)
    ]
    db.insert_chunks(book["id"], chunk_rows)
    print(f"Ingested {len(chunk_rows)} chunks for '{book['title']}' ({voice['slug']})")
    return len(chunk_rows)


def ingest_all(force: bool = False) -> int:
    total = 0
    for voice_path in sorted(config.VOICES_DIR.glob("*.yaml")):
        total += ingest_book(voice_path, force=force)
    return total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingest a book into the chunk corpus")
    parser.add_argument("--voice", help="Path to a single voice yaml; omit to ingest all voices/*.yaml")
    parser.add_argument("--force", action="store_true", help="Re-ingest even if chunks already exist")
    args = parser.parse_args()
    if args.voice:
        ingest_book(Path(args.voice), force=args.force)
    else:
        ingest_all(force=args.force)
