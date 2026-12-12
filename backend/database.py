from functools import lru_cache

from supabase import Client, create_client

from .config import require


@lru_cache
def get_db() -> Client:
    return create_client(require("SUPABASE_URL"), require("SUPABASE_SECRET_KEY"))
