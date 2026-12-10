from django.core.cache import cache
from django.db import DatabaseError

from questions.tasks import (
    BEST_MEMBERS_CACHE_KEY,
    POPULAR_TAGS_CACHE_KEY,
    SIDEBAR_CACHE_TIMEOUT,
    compute_best_members,
    compute_popular_tags,
)


def _get_or_populate_cache(key, compute_fn):
    try:
        cached = cache.get(key)
    except Exception:
        cached = None

    if cached is not None:
        return cached

    data = compute_fn()
    try:
        cache.set(key, data, timeout=SIDEBAR_CACHE_TIMEOUT)
    except Exception:
        pass
    return data


def sidebar(request):
    """Данные сайдбара из Redis-кеша с fallback в БД при промахе."""
    try:
        popular_tags = _get_or_populate_cache(POPULAR_TAGS_CACHE_KEY, compute_popular_tags)
        best_members = _get_or_populate_cache(BEST_MEMBERS_CACHE_KEY, compute_best_members)
    except (DatabaseError, Exception):
        popular_tags = []
        best_members = []

    return {
        'popular_tags': popular_tags,
        'best_members': best_members,
    }
