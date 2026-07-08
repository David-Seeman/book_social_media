"""Human-in-the-loop publishing. run_cycle.py only ever generates drafts -
nothing gets posted to a real platform except through approve_and_publish(),
called from the dashboard's Approve button (or manually below).

Run directly:
    python -m pipeline.approve 5     # approve and publish draft post #5
    python -m pipeline.approve 5 --reject
"""

import argparse
import datetime

from pipeline.db import get_db
from pipeline.publishers import get_publisher


def approve_and_publish(post_id: int) -> str:
    db = get_db()
    post = db.get_post(post_id)
    if post is None:
        raise ValueError(f"no such post: {post_id}")
    if post["status"] != "draft":
        raise ValueError(f"post {post_id} is not pending approval (status={post['status']})")

    publisher = get_publisher(post["platform"])
    platform_post_id = publisher.publish(post)
    db.update_post(
        post_id,
        status="published",
        published_at=datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None).isoformat(),
        platform_post_id=platform_post_id,
    )
    return platform_post_id


def reject(post_id: int) -> None:
    db = get_db()
    post = db.get_post(post_id)
    if post is None:
        raise ValueError(f"no such post: {post_id}")
    db.update_post(post_id, status="rejected")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Approve (and publish) or reject a draft post")
    parser.add_argument("post_id", type=int)
    parser.add_argument("--reject", action="store_true")
    args = parser.parse_args()

    if args.reject:
        reject(args.post_id)
        print(f"Rejected post {args.post_id}")
    else:
        platform_post_id = approve_and_publish(args.post_id)
        print(f"Published post {args.post_id} -> {platform_post_id}")
