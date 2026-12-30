"""Which exports an anonymous visitor started.

Every anonymous visitor shares one Arches user, so the visitor's session is all
that tells their exports, and the notifications about them, from anyone else's.
"""

ANONYMOUS_EXPORT_LOAD_IDS_SESSION_KEY = "lingo_anonymous_export_load_ids"


def remember_anonymous_export(session, load_id):
    session[ANONYMOUS_EXPORT_LOAD_IDS_SESSION_KEY] = [
        *get_anonymous_export_load_ids(session),
        str(load_id),
    ]


def get_anonymous_export_load_ids(session):
    return session.get(ANONYMOUS_EXPORT_LOAD_IDS_SESSION_KEY, [])
