import config
from pipeline.publishers.base import Publisher


class LinkedInPublisher(Publisher):
    """Scaffolded against LinkedIn's UGC Posts API. Not exercised against a
    live account in this session (no credentials were available). Set
    LINKEDIN_ACCESS_TOKEN and LINKEDIN_ORG_URN in .env, flip PUBLISH_MODE to
    "live", and verify with a single test post before trusting it in the
    cron job.
    """

    API_URL = "https://api.linkedin.com/v2/ugcPosts"

    def __init__(self):
        creds = config.PLATFORM_CREDS["linkedin"]
        self.access_token = creds["access_token"]
        self.org_urn = creds["org_urn"]
        if not self.access_token or not self.org_urn:
            raise RuntimeError(
                "PUBLISH_MODE=live but LINKEDIN_ACCESS_TOKEN/LINKEDIN_ORG_URN are not set"
            )

    def publish(self, post: dict) -> str:
        import requests

        body = post["body"]
        if post.get("cta_link"):
            body = f"{body}\n\n{post['cta_link']}"

        payload = {
            "author": self.org_urn,
            "lifecycleState": "PUBLISHED",
            "specificContent": {
                "com.linkedin.ugc.ShareContent": {
                    "shareCommentary": {"text": body},
                    "shareMediaCategory": "NONE",
                }
            },
            "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"},
        }
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "X-Restli-Protocol-Version": "2.0.0",
            "Content-Type": "application/json",
        }
        resp = requests.post(self.API_URL, json=payload, headers=headers, timeout=30)
        resp.raise_for_status()
        return resp.headers.get("x-restli-id") or resp.json().get("id", "unknown")
