"""A time limit for the Solr queries of the search services.

The services send ``timeAllowed`` with their queries, so a query that
is too expensive is given up by Solr instead of keeping it, and the
worker that waits for it, busy.

When the limit is hit Solr answers with whatever it has found so far
and marks the answer (``partialResults`` in the response header). Such
an answer is not complete in any respect: documents are missing, and
so are the facet counts and the highlighting. The services do not pass
it on: they report that the search took too long.

The limit is ``DEFAULT_TIME_ALLOWED`` milliseconds. A site sets another
value in the registry record ``kitconcept.solr.time_allowed``
(``IKitconceptSolrSettings``), a whole number of milliseconds, at least
1: the limit cannot be switched off.
"""

from plone.registry.interfaces import IRegistry
from zope.component import queryUtility

import logging


logger = logging.getLogger("kitconcept.solr")

REGISTRY_TIME_ALLOWED = "kitconcept.solr.time_allowed"

# Milliseconds. Far above what a search of the services takes, also a
# slow one (cold caches after a restart of Solr, a large index), and
# below the usual 60 seconds after which a proxy gives up the request.
DEFAULT_TIME_ALLOWED = 30000

MESSAGE = "The search took too long and was given up"


class SearchTimeLimitExceeded(Exception):
    """Solr gave up the query because it hit the time limit."""

    def __init__(self):
        super().__init__(MESSAGE)


def time_allowed() -> int:
    """The time limit in milliseconds.

    The value of the registry record, ``DEFAULT_TIME_ALLOWED`` if the
    record has no value or does not exist (a site that was not
    upgraded since the record was added).

    The schema of the record accepts only whole numbers from 1. The
    record of a site can still hold something else, if the site
    declared it with a field of its own: such a value is not used,
    since 0 or a negative number would switch the limit off.
    """
    registry = queryUtility(IRegistry)
    value = None if registry is None else registry.get(REGISTRY_TIME_ALLOWED)
    if value is None:
        return DEFAULT_TIME_ALLOWED
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        logger.warning(
            "Ignoring invalid %s [%r], using the default", REGISTRY_TIME_ALLOWED, value
        )
        return DEFAULT_TIME_ALLOWED
    return value


def time_limit_params() -> dict:
    """The query parameters that set the time limit."""
    return {"timeAllowed": time_allowed()}


def check_time_limit(response_header) -> None:
    """Raise SearchTimeLimitExceeded if the response header says so.

    Solr sets ``partialResults`` to true, or to "omitted" if it was
    asked not to send partial results.
    """
    if isinstance(response_header, dict) and response_header.get("partialResults"):
        raise SearchTimeLimitExceeded()
