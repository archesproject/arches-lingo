import re
from urllib.parse import urlparse

from django.conf import settings
from django.urls import resolve

SPA_FALLBACK_URL_NAME = "spa-fallback"

# Unknown paths under these prefixes keep Django's own 404: clients of the APIs,
# the admin, OAuth and static or media files expect one, not the app's HTML.
NON_SPA_PATH_PREFIXES = ("api", "admin", "o", "i18n", "silk")


def build_spa_fallback_pattern():
    excluded_prefixes = {
        *NON_SPA_PATH_PREFIXES,
        get_first_path_segment(settings.STATIC_URL),
        get_first_path_segment(settings.MEDIA_URL),
    } - {""}
    excluded_prefix_alternatives = "|".join(
        re.escape(prefix) for prefix in sorted(excluded_prefixes)
    )
    return rf"^(?!(?:{excluded_prefix_alternatives})(?:/|$)).*$"


def get_first_path_segment(url):
    return urlparse(url or "").path.strip("/").split("/")[0]


def get_slash_appended_path(request):
    """The fallback matches every path, so Django's APPEND_SLASH redirect
    never sees an unmatched one. Redirect here instead when only the trailing
    slash is missing from a path that something other than the fallback serves.
    """
    if not settings.APPEND_SLASH or request.path_info.endswith("/"):
        return None
    # The fallback itself matches any path it serves, so this always resolves.
    match = resolve(f"{request.path_info}/", getattr(request, "urlconf", None))
    if match.url_name == SPA_FALLBACK_URL_NAME:
        return None
    return request.get_full_path(force_append_slash=True)
