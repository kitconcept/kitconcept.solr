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
    "date on a number field": [["_version_", "date-range", {"ge": "NOW-1DAY"}]],
    "date math out of range": [
        ["created", "date-range", {"ge": "NOW+99999999999YEARS"}]
    ],
    "number on a date field": [["created", "date-range", {"ge": "42"}]],
}


MESSAGE = (
    "Solr rejected the query: a field name, a value or a parameter of the "
    "request does not fit the Solr schema"
)


class TestSolrRejectsTheQuery:
    @pytest.mark.parametrize("name", sorted(CONDITIONS))
    def test_bad_request(self, get_response, name):
        response = get_response(
            "/@solr", {"q": "", "extra_conditions": encoded(CONDITIONS[name])}
        )
        assert response.status_code == 400
        data = response.json()
        assert data["type"] == "BadRequest"
        assert data["message"] == MESSAGE
        # nothing of the message of Solr
        assert "undefined" not in data["message"]
        assert "nosuchfield" not in data["message"]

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

    @pytest.mark.parametrize("code", [400, "400"])
    def test_suggest(self, get_response, code):
        """No parameter of this service leads here: Solr is made to reject."""

        def rejected(self, url, headers):
            raise SolrConnectionException(code, "Bad Request", "rejected by the test")

        with mock.patch.object(SolrConnection, "doGet", rejected):
            response = get_response("/@solr-suggest", {"query": "public"})
        assert response.status_code == 400
        assert response.json()["message"] == MESSAGE
        assert "rejected by the test" not in response.text
