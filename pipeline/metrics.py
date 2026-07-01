"""Engagement metrics collection. MockMetricsCollector fabricates plausible
numbers (seeded by post id, so re-runs are stable) whenever PUBLISH_MODE is
"stub" - this is what lets the dashboard demonstrate real analytics UX
before any social accounts are connected. Swap in the real per-platform
collectors once PUBLISH_MODE=live.
"""

import datetime
import math
import random

import config


class MockMetricsCollector:
    """Fabricates a saturating-growth curve (numbers rise for the first ~2
    days after "publish" then plateau, like real organic reach) seeded by
    post id so re-collecting is stable within the same hour but still
    produces a believable trend line as the cron job runs day over day.
    """

    def collect(self, post: dict) -> dict:
        published_at = post.get("published_at")
        hours = 0.0
        if published_at:
            published_dt = datetime.datetime.fromisoformat(published_at)
            now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
            hours = max((now - published_dt).total_seconds() / 3600, 0)

        base_rng = random.Random(post["id"])
        max_impressions = base_rng.randint(2000, 8000)
        growth = 1 - math.exp(-hours / 48)
        jitter = random.Random(f"{post['id']}-{int(hours)}").uniform(0.95, 1.05)

        impressions = max(int(max_impressions * growth * jitter), 1)
        reach = int(impressions * base_rng.uniform(0.6, 0.9))
        likes = int(impressions * base_rng.uniform(0.01, 0.05))
        comments = int(likes * base_rng.uniform(0.02, 0.15))
        shares = int(likes * base_rng.uniform(0.02, 0.1))
        clicks = int(impressions * base_rng.uniform(0.005, 0.03))
        engagement_rate = round((likes + comments + shares) / max(impressions, 1) * 100, 2)
        return {
            "impressions": impressions,
            "reach": reach,
            "engagement_rate": engagement_rate,
            "clicks": clicks,
            "likes": likes,
            "comments": comments,
            "shares": shares,
        }


class LinkedInMetricsCollector:
    """Scaffolded against LinkedIn's Organization Social Actions/Analytics
    API. Not implemented - not exercised without real credentials."""

    def collect(self, post: dict) -> dict:
        raise NotImplementedError("Wire up LinkedIn's analytics API once PUBLISH_MODE=live")


class XMetricsCollector:
    """Scaffolded against X API v2 tweet public_metrics. Not implemented -
    not exercised without real credentials."""

    def collect(self, post: dict) -> dict:
        raise NotImplementedError("Wire up X's public_metrics endpoint once PUBLISH_MODE=live")


class InstagramMetricsCollector:
    """Scaffolded against the Instagram Graph API media insights endpoint.
    Not implemented - not exercised without real credentials."""

    def collect(self, post: dict) -> dict:
        raise NotImplementedError("Wire up Instagram's media insights endpoint once PUBLISH_MODE=live")


_REAL_COLLECTORS = {
    "linkedin": LinkedInMetricsCollector,
    "x": XMetricsCollector,
    "instagram": InstagramMetricsCollector,
}


def get_collector(platform: str):
    if config.PUBLISH_MODE == "live":
        return _REAL_COLLECTORS[platform]()
    return MockMetricsCollector()
