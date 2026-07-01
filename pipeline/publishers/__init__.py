import config


def get_publisher(platform: str):
    """Returns the StubPublisher unless PUBLISH_MODE=live, in which case it
    returns the real per-platform publisher (which itself raises if that
    platform's credentials aren't configured)."""
    if config.PUBLISH_MODE == "live":
        if platform == "linkedin":
            from pipeline.publishers.linkedin import LinkedInPublisher

            return LinkedInPublisher()
        if platform == "x":
            from pipeline.publishers.twitter import XPublisher

            return XPublisher()
        if platform == "instagram":
            from pipeline.publishers.instagram import InstagramPublisher

            return InstagramPublisher()
        raise ValueError(f"Unknown platform: {platform}")

    from pipeline.publishers.stub import StubPublisher

    return StubPublisher(platform)
