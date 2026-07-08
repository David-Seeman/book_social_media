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
from pipeline.db import parse_naive_utc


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
            published_dt = parse_naive_utc(published_at)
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
    """Reads real engagement via X API v2's tweet lookup endpoint, using the
    same OAuth 1.0a user-context credentials as XPublisher. Not exercised
    against a real tweet in this build (no live-published tweet existed to
    test against) - if it 404s/403s on a given post, check that the post's
    platform_post_id is a real tweet id (posts published while
    PUBLISH_MODE=stub have a fake "stub-x-..." id and will always fail here).
    """

    def collect(self, post: dict) -> dict:
        from requests_oauthlib import OAuth1Session

        tweet_id = post.get("platform_post_id")
        if not tweet_id:
            raise RuntimeError("post has no platform_post_id - was it actually published to X?")

        creds = config.PLATFORM_CREDS["x"]
        session = OAuth1Session(
            creds["api_key"],
            client_secret=creds["api_secret"],
            resource_owner_key=creds["access_token"],
            resource_owner_secret=creds["access_secret"],
        )
        resp = session.get(
            f"https://api.twitter.com/2/tweets/{tweet_id}",
            params={"tweet.fields": "public_metrics"},
            timeout=15,
        )
        resp.raise_for_status()
        m = resp.json()["data"]["public_metrics"]

        impressions = m.get("impression_count", 0)
        likes = m.get("like_count", 0)
        comments = m.get("reply_count", 0)
        shares = m.get("retweet_count", 0) + m.get("quote_count", 0)
        engagement_rate = round((likes + comments + shares) / max(impressions, 1) * 100, 2)
        return {
            "impressions": impressions,
            "reach": impressions,  # X's API doesn't expose a separate reach figure
            "engagement_rate": engagement_rate,
            "clicks": 0,  # not exposed here - use the UTM-tagged link + your analytics platform for clicks
            "likes": likes,
            "comments": comments,
            "shares": shares,
        }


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
