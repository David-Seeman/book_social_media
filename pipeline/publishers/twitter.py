import config
from pipeline.publishers.base import Publisher

TWEET_URL = "https://api.twitter.com/2/tweets"


class XPublisher(Publisher):
    """Scaffolded against X API v2's tweet-create endpoint using OAuth1 user
    context. Not exercised against a live account in this session (no
    credentials were available). Set the X_* credentials in .env, flip
    PUBLISH_MODE to "live", and verify with a single test post before
    trusting it in the cron job.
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
        if post.get("cta_link"):
            body = f"{body}\n{post['cta_link']}"

        session = OAuth1Session(
            self.api_key,
            client_secret=self.api_secret,
            resource_owner_key=self.access_token,
            resource_owner_secret=self.access_secret,
        )
        resp = session.post(TWEET_URL, json={"text": body}, timeout=30)
        resp.raise_for_status()
        return resp.json()["data"]["id"]
