"""Valid looking input that Solr itself rejects is a 400, not a 500.

The services cannot know the schema, so a condition can pass their
checks and still be wrong for it. Solr then rejects the query.
"""

from collective.solr.exceptions import SolrConnectionException
from collective.solr.solr import SolrConnection
from unittest import mock

import base64
import json
import pytest


def encoded(o) -> str:
    return base64.b64encode(json.dumps(o).encode("utf-8")).decode("ascii")


CONDITIONS = {
    "field that does not exist": [["nosuchfield", "string", {"in": ["x"]}]],
    "magic field name in another case": [
        ["_QUERY_", "string", {"in": ["{!join from=Language to=Language}Title:x"]}]
    ],
    "date on a number field": [["chunk_index", "date-range", {"ge": "NOW-1DAY"}]],
    "date math out of range": [
        ["created", "date-range", {"ge": "NOW+99999999999YEARS"}]
    ],
    "number on a date field": [["created", "date-range", {"ge": "42"}]],
}


MESSAGE = (
    "Solr rejected the query: a field name, a value or a parameter of the "
    "request does not fit the Solr schema"
)

RAG_PARAMS = {"q": "How much vacation do I get?"}

VALID_CONDITIONS = [["portal_type", "string", {"in": ["Document"]}]]


def rejecting(search, rejected):
    """A search of the Solr connection that rejects some of the queries."""

    def func(self, **params):
        if rejected(params):
            raise SolrConnectionException(400, "Bad Request", "rejected by the test")
        return search(self, **params)

    return func


def is_knn_query(params) -> bool:
    return params["q"].startswith("{!knn")


def is_follow_up_query(params) -> bool:
    return "fq" not in params


class TestSolrRejectsTheQuery:
    @pytest.mark.parametrize(
        "path,params", [("/@solr", {"q": ""}), ("/@solr-suggest", {"query": "public"})]
    )
    @pytest.mark.parametrize("name", sorted(CONDITIONS))
    def test_bad_request(self, get_response, path, params, name):
        response = get_response(
            path, {**params, "extra_conditions": encoded(CONDITIONS[name])}
        )
        assert response.status_code == 400
        data = response.json()
        assert data["type"] == "BadRequest"
        assert data["message"] == MESSAGE
        # nothing of the message of Solr
        assert "undefined" not in data["message"]
        assert "nosuchfield" not in data["message"]

    @pytest.mark.parametrize("name", sorted(CONDITIONS))
    def test_rag_search_bad_request(self, get_response, name):
        response = get_response(
            "/@rag-search",
            {"q": "vacation", "extra_conditions": encoded(CONDITIONS[name])},
        )
        assert response.status_code == 400
        data = response.json()
        assert data["type"] == "BadRequest"
        assert data["message"] == MESSAGE
        assert "nosuchfield" not in response.text

    @pytest.mark.parametrize(
        "conditions",
        [{"nosuchfield": {"c": {"x": True}}}, {"_QUERY_": {"c": {"x": 1}}}],
    )
    def test_facet_condition(self, get_response, conditions):
        response = get_response(
            "/@solr", {"q": "", "facet_conditions": encoded(conditions)}
        )
        assert response.status_code == 400
        assert response.json()["type"] == "BadRequest"


class TestRagSearchSolrRejectsWithoutConditions:
    """Without conditions the request cannot make Solr reject a query.

    Solr then rejects it for a reason of the site (provoked here by a
    connection that rejects), and so the service reports a Solr error.
    The same goes for the follow-up queries, which carry no input of
    the request, whatever the request carries.
    """

    def get(self, get_response, rejected, **params):
        search = rejecting(SolrConnection.search, rejected)
        with mock.patch.object(SolrConnection, "search", search):
            return get_response("/@rag-search", {**RAG_PARAMS, **params})

    def assert_solr_unavailable(self, response):
        assert response.status_code == 200
        data = response.json()
        assert data["error_code"] == "solr_unavailable"
        assert data["sources"] == []
        assert data["answer"] is None

    def test_the_request_works(self, get_response):
        response = self.get(get_response, lambda params: False)
        assert response.status_code == 200
        assert response.json()["error_code"] is None
        assert "public-page" in response.text

    @pytest.mark.parametrize(
        "params",
        [
            {},
            {"extra_conditions": ""},
            {"extra_conditions": encoded([])},
            {"lang": "en"},
            {"lang": "AND"},
            {"path_prefix": "/public-folder"},
        ],
    )
    def test_retrieval_query_without_conditions(self, get_response, params):
        response = self.get(get_response, is_knn_query, **params)
        self.assert_solr_unavailable(response)

    def test_retrieval_query_with_conditions(self, get_response):
        response = self.get(
            get_response, is_knn_query, extra_conditions=encoded(VALID_CONDITIONS)
        )
        assert response.status_code == 400
        assert response.json()["message"] == MESSAGE
        assert "rejected by the test" not in response.text

    @pytest.mark.parametrize("params", [{}, {"extra_conditions": encoded([])}])
    def test_follow_up_query_without_conditions(self, get_response, params):
        response = self.get(get_response, is_follow_up_query, **params)
        self.assert_solr_unavailable(response)

    def test_follow_up_query_with_conditions(self, get_response):
        response = self.get(
            get_response,
            is_follow_up_query,
            extra_conditions=encoded(VALID_CONDITIONS),
        )
        self.assert_solr_unavailable(response)
