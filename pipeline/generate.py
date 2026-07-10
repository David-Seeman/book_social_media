"""Post generation: pick the least-used matching chunk for a (book, platform)
pair, turn it into a platform-native draft post in the book's voice, tag it
with a UTM link, and store it as a draft.

Run directly for manual testing (bypasses the weekly cadence check that
run_cycle.py applies):
    python pipeline/generate.py --voice voices/startup_funding_handbook.yaml --platform linkedin
"""

import argparse
import re
from pathlib import Path

import yaml

import config
from pipeline.db import get_db

PLATFORM_RULES = {
    "linkedin": {
        "min_chars": 800,
        "max_chars": 1200,
        "style": "long-form insight post structured as hook -> insight -> CTA, written for professional sharing and comment engagement",
    },
    "x": {
        "max_chars": 270,
        "style": "concise, punchy, standalone post designed for retweet and reply velocity, with a short hashtag strategy",
    },
    "instagram": {
        "max_chars": 2200,
        "style": "caption-led post with a strong visual or carousel concept called out in brackets, designed for save-and-share behavior, ending in a hashtag block",
    },
}


def load_voice(voice_path: Path) -> dict:
    return yaml.safe_load(Path(voice_path).read_text())


def load_all_voices() -> dict:
    return {
        v["slug"]: v
        for v in (load_voice(p) for p in sorted(config.VOICES_DIR.glob("*.yaml")))
    }


def build_utm_link(base_url: str, platform: str, book_slug: str, content_id=None) -> str:
    """content_id (e.g. the source chunk id) makes the link unique per post,
    so clicks can be attributed to an individual post rather than only to a
    (book, platform) pair.
    """
    if not base_url:
        return ""
    sep = "&" if "?" in base_url else "?"
    link = f"{base_url}{sep}utm_source={platform}&utm_medium=social&utm_campaign={book_slug}"
    if content_id is not None:
        link += f"&utm_content=post-{content_id}"
    return link


def _template_generate(voice: dict, platform: str, chunk: dict) -> str:
    """Deterministic, no-LLM fallback so the pipeline is fully runnable and
    demoable with zero API keys configured."""
    sentences = re.split(r"(?<=[.!?])\s+", chunk["text"].strip())
    hook = sentences[0]
    rest = " ".join(sentences[1:])
    cta = voice.get("cta_text", "Learn more")

    if platform == "linkedin":
        post = f"{hook}\n\n{rest}\n\n{cta} - link in comments."
    elif platform == "x":
        supporting = sentences[1] if len(sentences) > 1 else ""
        hashtags = "#StartupFunding #VC" if "funding" in voice["slug"] else "#Entrepreneurship #CanadianFounders"
        post = f"{hook} {supporting}\n\n{hashtags}"
        post = post[: PLATFORM_RULES["x"]["max_chars"]]
    else:  # instagram
        visual = "[Carousel concept: quote card with the key line, swipe for the full breakdown]"
        hashtags = "#StartupLife #FounderStory #Entrepreneurship #Canada"
        post = f"{hook}\n\n{rest}\n\n{visual}\n\n{cta}: link in bio.\n\n{hashtags}"
    return post.strip()


def _llm_generate(voice: dict, platform: str, chunk: dict) -> str:
    import anthropic

    rules = PLATFORM_RULES[platform]
    length_rule = (
        f"Target length: {rules['min_chars']}-{rules['max_chars']} characters."
        if "min_chars" in rules
        else f"Max length: {rules['max_chars']} characters."
    )
    style_notes = "\n".join(f"- {s}" for s in voice.get("style_notes", []))
    system_prompt = (
        f'You write social media posts for the book "{voice["title"]}".\n'
        f"Tone: {voice['tone'].strip()}\n"
        f"Style notes:\n{style_notes}\n\n"
        f"Platform: {platform}. Style: {rules['style']}.\n"
        f"{length_rule}\n"
        f"CTA orientation: {voice['cta_orientation']}\n"
        "Ground every claim in the source passage the user gives you - do not invent "
        "facts, numbers, or names that are not present in it.\n"
        "Use every person's name EXACTLY as spelled in the source passage, character "
        "for character. Never substitute a different name, even one that sounds "
        "similar or that you associate with the same topic - the people in these "
        "passages are fictional and must not be conflated with real public figures.\n"
        "Output only the post text, nothing else."
    )
    user_prompt = f"Source passage:\n\n{chunk['text']}\n\nWrite one {platform} post from this passage."

    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    resp = client.messages.create(
        model="claude-sonnet-4-5",
        max_tokens=600,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
    )
    return resp.content[0].text.strip()


def generate_body(voice: dict, platform: str, chunk: dict) -> str:
    if config.ANTHROPIC_API_KEY:
        try:
            return _llm_generate(voice, platform, chunk)
        except Exception as e:
            print(f"LLM generation failed ({e}), falling back to template")
    return _template_generate(voice, platform, chunk)


def generate_post(db, book: dict, voice: dict, platform: str):
    """Generates and stores one draft post. Returns the new post id, or None
    if the book has no chunks matching the voice's preferred content types
    (run ingest.py first)."""
    content_types = voice.get("preferred_content_types") or None
    chunk = db.get_least_used_chunk(book["id"], content_types)
    if not chunk:
        return None

    body = generate_body(voice, platform, chunk)
    link = build_utm_link(voice.get("base_url", ""), platform, voice["slug"], content_id=chunk["id"])

    post_id = db.insert_post(
        {
            "book_id": book["id"],
            "platform": platform,
            "status": "draft",
            "body": body,
            "cta_link": link,
            "source_chunk_ids": str(chunk["id"]),
        }
    )
    db.mark_chunk_used(chunk["id"])
    return post_id


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate one draft post (manual testing)")
    parser.add_argument("--voice", required=True, help="Path to a voice yaml")
    parser.add_argument("--platform", required=True, choices=list(PLATFORM_RULES))
    args = parser.parse_args()

    db = get_db()
    voice = load_voice(args.voice)
    book = db.get_or_create_book(voice["slug"], voice["title"], voice.get("base_url", ""))
    pid = generate_post(db, book, voice, args.platform)
    if pid is None:
        print("No chunks available - run pipeline/ingest.py first")
    else:
        post = db.get_post(pid)
        print(f"Draft post #{pid} ({args.platform}):\n\n{post['body']}\n\nCTA link: {post['cta_link']}")
