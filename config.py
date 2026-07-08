import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT_DIR = Path(__file__).parent
BOOKS_DIR = ROOT_DIR / "books"
VOICES_DIR = ROOT_DIR / "voices"

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip()
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "").strip()
DB_BACKEND = "supabase" if SUPABASE_URL and SUPABASE_KEY else "sqlite"
SQLITE_PATH = os.environ.get("SQLITE_PATH", str(ROOT_DIR / "local.db"))

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "").strip()

PUBLISH_MODE = os.environ.get("PUBLISH_MODE", "stub").strip().lower()
assert PUBLISH_MODE in ("stub", "live"), "PUBLISH_MODE must be 'stub' or 'live'"

PLATFORMS = ["linkedin", "x", "instagram"]

# Which platforms run_cycle.py actually processes. Defaults to all three;
# set e.g. ENABLED_PLATFORMS=x to deploy live on just one platform without
# generating/erroring on drafts for the others.
_enabled = os.environ.get("ENABLED_PLATFORMS", "").strip()
ENABLED_PLATFORMS = [p.strip() for p in _enabled.split(",") if p.strip()] if _enabled else PLATFORMS
for _p in ENABLED_PLATFORMS:
    assert _p in PLATFORMS, f"Unknown platform in ENABLED_PLATFORMS: {_p}"

POSTS_PER_WEEK_PER_PLATFORM = int(os.environ.get("POSTS_PER_WEEK_PER_PLATFORM", "3"))
DAYS_BETWEEN_POSTS = 7 / POSTS_PER_WEEK_PER_PLATFORM

PLATFORM_CREDS = {
    "linkedin": {
        "access_token": os.environ.get("LINKEDIN_ACCESS_TOKEN", ""),
        "org_urn": os.environ.get("LINKEDIN_ORG_URN", ""),
    },
    "x": {
        "api_key": os.environ.get("X_API_KEY", ""),
        "api_secret": os.environ.get("X_API_SECRET", ""),
        "access_token": os.environ.get("X_ACCESS_TOKEN", ""),
        "access_secret": os.environ.get("X_ACCESS_SECRET", ""),
    },
    "instagram": {
        "access_token": os.environ.get("INSTAGRAM_ACCESS_TOKEN", ""),
        "business_account_id": os.environ.get("INSTAGRAM_BUSINESS_ACCOUNT_ID", ""),
    },
}
