"""Orchestrator invoked by the scheduled GitHub Actions job (and runnable
manually). For every (book, platform) pair that hasn't had a post generated
in the last ~2.33 days (7 days / 3 posts-per-week), generates a draft,
"publishes" it (stub or live depending on PUBLISH_MODE), refreshes
engagement metrics for every published post, and logs a summary row to
cycle_runs so the dashboard can show whether the system is actually running.

Run directly:
    python pipeline/run_cycle.py
    python pipeline/run_cycle.py --force   # ignore cadence, generate+publish now
                                            # for every enabled (book, platform)
                                            # pair - will hit real platforms if
                                            # PUBLISH_MODE=live, use deliberately
"""

import argparse
import datetime
import traceback

import config
from pipeline.db import get_db
from pipeline.generate import generate_post, load_all_voices
from pipeline.metrics import get_collector
from pipeline.publishers import get_publisher


def is_due(db, book: dict, platform: str) -> bool:
    last = db.get_last_post_time(book["id"], platform)
    if last is None:
        return True
    return (datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) - last) >= datetime.timedelta(days=config.DAYS_BETWEEN_POSTS)


def run_cycle(force: bool = False):
    db = get_db()
    voices = load_all_voices()
    errors = []
    books_processed = 0
    posts_generated = 0
    posts_published = 0

    for slug, voice in voices.items():
        book = db.get_or_create_book(slug, voice["title"], voice.get("base_url", ""))
        books_processed += 1

        for platform in config.ENABLED_PLATFORMS:
            try:
                if not force and not is_due(db, book, platform):
                    continue

                post_id = generate_post(db, book, voice, platform)
                if post_id is None:
                    errors.append(f"{slug}/{platform}: no chunks available, run ingest.py first")
                    continue
                posts_generated += 1
                post = db.get_post(post_id)

                publisher = get_publisher(platform)
                platform_post_id = publisher.publish(post)
                db.update_post(
                    post_id,
                    status="published",
                    published_at=datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None).isoformat(),
                    platform_post_id=platform_post_id,
                )
                posts_published += 1
            except Exception as e:
                errors.append(f"{slug}/{platform}: {e}")
                traceback.print_exc()

    for post in db.list_posts(limit=500):
        if post["status"] != "published":
            continue
        try:
            collector = get_collector(post["platform"])
            db.insert_metrics(post["id"], collector.collect(post))
        except Exception as e:
            errors.append(f"metrics/{post['platform']}/post-{post['id']}: {e}")

    db.insert_cycle_run(
        {
            "books_processed": books_processed,
            "posts_generated": posts_generated,
            "posts_published": posts_published,
            "errors": "; ".join(errors),
        }
    )
    print(
        f"Cycle complete: {books_processed} books, {posts_generated} generated, "
        f"{posts_published} published, {len(errors)} errors"
    )
    for e in errors:
        print(f"  ! {e}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run one content cycle")
    parser.add_argument(
        "--force", action="store_true", help="Ignore cadence and generate+publish now"
    )
    args = parser.parse_args()
    run_cycle(force=args.force)
