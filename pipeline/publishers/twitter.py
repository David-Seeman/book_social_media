import config
from pipeline.publishers.base import Publisher

TWEET_URL = "https://api.twitter.com/2/tweets"
TWEET_MAX_CHARS = 280
# X wraps any URL to a fixed-length t.co link regardless of its real length.
TCO_LINK_CHARS = 23

# X does not count characters with len(). Per the twitter-text reference
# implementation, codepoints in these ranges weigh 1; everything else
# (emoji, CJK, and notably "…" U+2026) weighs 2. Getting this wrong by even
# one point matters: a non-Premium account sending weighted length > 280 is
# refused with an opaque 403 "You are not permitted to perform this action"
# (long posts are a Premium feature), not a helpful length error.
_WEIGHT_ONE_RANGES = ((0, 4351), (8192, 8205), (8208, 8223), (8242, 8247))


def x_weighted_len(text: str) -> int:
    return sum(
        1 if any(lo <= ord(ch) <= hi for lo, hi in _WEIGHT_ONE_RANGES) else 2
        for ch in text
    )


def truncate_for_x(body: str, weighted_budget: int) -> str:
    """Truncate body so its X-weighted length fits weighted_budget, appending
    an ellipsis (which itself weighs 2) when anything was cut."""
    if x_weighted_len(body) <= weighted_budget:
        return body
    kept = []
    used = 0
    for ch in body:
        w = 1 if any(lo <= ord(ch) <= hi for lo, hi in _WEIGHT_ONE_RANGES) else 2
        if used + w > weighted_budget - 2:  # reserve 2 for the ellipsis
            break
        kept.append(ch)
        used += w
    return "".join(kept).rstrip() + "…"


class XPublisher(Publisher):
    """Against X API v2's tweet-create endpoint using OAuth1 user context.
    Verified against a real account: generate.py's platform char budget only
    covers the body text, not the CTA link appended here, so publish() must
    reserve room for the link (t.co-shortened, fixed length) and truncate
    the body by X-weighted length if the combination would exceed 280.
    """

    def __init__(self):
        creds = config.PLATFORM_CREDS["x"]
        self.api_key = creds["api_key"]
        self.api_secret = creds["api_secret"]
        self.access_token = creds["access_token"]
        self.access_secret = creds["access_secret"]
        if not all([self.api_key, self.api_secret, self.access_token, self.access_secret]):
            raise RuntimeError("PUBLISH_MODE=live but X_* credentials are not fully set")

    def publish(self, post: dict) -> str:
        from requests_oauthlib import OAuth1Session

        body = post["body"]
        link = post.get("cta_link") or ""
        reserved = TCO_LINK_CHARS + 1 if link else 0  # +1 for the separating newline
        body = truncate_for_x(body, TWEET_MAX_CHARS - reserved)
        if link:
            body = f"{body}\n{link}"

        session = OAuth1Session(
            self.api_key,
            client_secret=self.api_secret,
            resource_owner_key=self.access_token,
            resource_owner_secret=self.access_secret,
        )
        resp = session.post(TWEET_URL, json={"text": body}, timeout=30)
        resp.raise_for_status()
        return resp.json()["data"]["id"]
