class Publisher:
    """publish(post) -> platform_post_id (str). Implementations should raise
    on failure rather than silently returning a fake id."""

    def publish(self, post: dict) -> str:
        raise NotImplementedError
