from supabase import Client, ClientOptions, create_client

from app.config.settings import settings


def get_supabase_client() -> Client:
    # Each request brings its own token. Never share a cached session across users.
    return create_client(
        str(settings.supabase_url),
        settings.supabase_publishable_key.get_secret_value(),
        options=ClientOptions(auto_refresh_token=False, persist_session=False),
    )
