import config
from pipeline.publishers.base import Publisher

TWEET_URL = "https://api.twitter.com/2/tweets"
TWEET_MAX_CHARS = 280
# X wraps any URL to a fixed-length t.co link regardless of its real length.
TCO_LINK_CHARS = 23


class XPublisher(Publisher):
    """Against X API v2's tweet-create endpoint using OAuth1 user context.
    Verified against a real account: generate.py's platform char budget only
    covers the body text, not the CTA link appended here, so publish() must
    reserve room for the link (t.co-shortened, fixed length) and truncate
    the body itself if the combination would exceed X's real 280-char limit.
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
        max_body_chars = TWEET_MAX_CHARS - reserved
        if len(body) > max_body_chars:
            body = body[: max_body_chars - 1].rstrip() + "…"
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
