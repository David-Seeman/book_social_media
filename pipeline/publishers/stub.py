import random
import string
import time

from pipeline.publishers.base import Publisher


class StubPublisher(Publisher):
    """Default publisher when PUBLISH_MODE=stub. Does not contact any
    platform - it logs what it would have posted and fabricates a plausible
    id so the rest of the pipeline (metrics, dashboard) has something real
    to work with before any social accounts are connected.
    """

    def __init__(self, platform: str):
        self.platform = platform

    def publish(self, post: dict) -> str:
        suffix = "".join(random.choices(string.ascii_lowercase + string.digits, k=6))
        fake_id = f"stub-{self.platform}-{int(time.time())}-{suffix}"
        print(f"[stub publish -> {self.platform}] {post['body'][:80]!r}...")
        return fake_id
