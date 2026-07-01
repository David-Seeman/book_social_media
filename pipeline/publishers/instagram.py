import config
from pipeline.publishers.base import Publisher


class InstagramPublisher(Publisher):
    """Scaffolded against the Instagram Graph API's two-step media publish
    flow (create a media container, then publish it). Deliberately stops
    short of a working implementation: the Graph API cannot publish a
    text-only post, every post needs an image or video URL, and image/video
    creation is explicitly out of scope per the SOW. Wire up the two-step
    call once there is an image source (stock image mapping, generated
    quote cards, etc.) to draw from.
    """

    def __init__(self):
        creds = config.PLATFORM_CREDS["instagram"]
        self.access_token = creds["access_token"]
        self.business_account_id = creds["business_account_id"]
        if not self.access_token or not self.business_account_id:
            raise RuntimeError(
                "PUBLISH_MODE=live but INSTAGRAM_ACCESS_TOKEN/INSTAGRAM_BUSINESS_ACCOUNT_ID "
                "are not set"
            )

    def publish(self, post: dict) -> str:
        raise NotImplementedError(
            "Instagram publishing needs an image_url on the post - no image pipeline "
            "exists yet. See the Graph API's /media (create container) then "
            "/media_publish flow to implement once one does."
        )
