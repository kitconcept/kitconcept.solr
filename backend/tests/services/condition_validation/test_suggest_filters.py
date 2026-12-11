"""The filters of the suggestions are sent as separate filter queries.

They used to be joined with AND into a single filter query. The result
must be the same: for each request the filter queries that the service
sends are also sent to Solr joined, as before, and both results are
compared.
"""

from collective.solr.solr import SolrConnection
from unittest import mock

import base64
import json
import pytest
import requests
import urllib.parse


def encoded(o) -> str:
    return base64.b64encode(json.dumps(o).encode("utf-8")).decode("ascii")


TYPE_PAGE = encoded([["portal_type", "string", {"in": ["Document"]}]])
TYPE_LINK = encoded([["portal_type", "string", {"in": ["Link"]}]])
RECENT = encoded([["created", "date-range", {"ge": "NOW-1DAY"}]])
OLD = encoded([["created", "date-range", {"le": "NOW-1DAY"}]])
BOTH = encoded([
    ["portal_type", "string", {"in": ["Document", "Link"]}],
    ["created", "date-range", {"ge": "NOW-1DAY", "le": "NOW+1DAY"}],
])

# The parameters of a request, and the ids of the suggested documents
CASES = [
    ({"query": "public"}, ["public-folder", "public-page"]),
    ({"query": "public", "lang": "en"}, ["public-folder", "public-page"]),
    ({"query": "public", "lang": "de"}, []),
    ({"query": "public", "path_prefix": "/public-folder"}, ["public-folder"]),
    ({"query": "page", "path_prefix": "/public-folder"}, ["inner-page"]),
    (
        {"query": "public", "extra_conditions": TYPE_PAGE},
        ["public-folder", "public-page"],
    ),
    ({"query": "public", "extra_conditions": TYPE_LINK}, ["public-link"]),
    (
        {"query": "public", "extra_conditions": RECENT},
        ["public-folder", "public-page"],
    ),
    ({"query": "public", "extra_conditions": OLD}, []),
    (
        {"query": "public", "extra_conditions": BOTH},
        ["public-folder", "public-link", "public-page"],
    ),
    (
        {
            "query": "public",
            "lang": "en",
            "path_prefix": "/public-folder",
            "extra_conditions": BOTH,
        },
        ["public-folder"],
    ),
    ({"query": "zanzibar"}, []),
    ({"query": ""}, None),
]


@pytest.fixture
def sent_queries():
    """Record the query strings that the service sends to Solr."""
    sent = []
    do_get = SolrConnection.doGet

    def recording_get(self, url, headers):
        sent.append(urllib.parse.urlparse(url).query)
        return do_get(self, url, headers)

    with mock.patch.object(SolrConnection, "doGet", recording_get):
        yield sent


class TestSuggestFilterQueries:
    @pytest.mark.parametrize("params,expected", CASES)
    def test_same_result_as_one_joined_filter(
        self, get_response, sent_queries, solr_port, params, expected
    ):
        response = get_response("/@solr-suggest", params)
        assert response.status_code == 200
        suggested = sorted(
            item["@id"].rsplit("/", 1)[-1] for item in response.json()["suggestions"]
        )
        if expected is not None:
            assert suggested == expected
        assert "secret-page" not in suggested

        (query,) = sent_queries
        sent = urllib.parse.parse_qs(query)
        filters = sent["fq"]
        assert len(filters) >= 3

        def uids(fq) -> list:
            solr_response = requests.get(
                f"http://localhost:{solr_port}/solr/plone/suggest",
                params={**sent, "fq": fq, "fl": "UID", "rows": 100},
                timeout=10,
            )
            docs = solr_response.json()["response"]["docs"]
            return sorted(doc["UID"] for doc in docs)

        assert uids(filters) == uids(" AND ".join(filters))
