"""extra_conditions: a field name or a range bound cannot leave its place.

The constructs below are query syntax in the place of a field name or
of a range bound. Each of them is sent twice, once with a term that
only the private document has and once with a term that no document
has: the services must reject both, in the same way.
"""

import base64
import json
import pytest


# A term of the private document, and one that no document has.
HIDDEN_TERM = "zanzibar"
ABSENT_TERM = "zanzibax"


JOIN = "{!join from=Language to=Language}"

# The base parameters of each service: a query that finds the public
# documents.
SERVICES = [
    ("/@solr", {"q": ""}),
    ("/@solr", {"q": "vacation"}),
    ("/@solr-suggest", {"query": "public"}),
    ("/@rag-search", {"q": "How much vacation do I get?"}),
]


def encoded(o) -> str:
    return base64.b64encode(json.dumps(o).encode("utf-8")).decode("ascii")


def constructs(term: str) -> dict:
    nested = f"_query_:\"{{!join from=Language to=Language v='Title:{term}'}}\""
    return {
        "local params join": [[f"{JOIN}Title", "string", {"in": [term]}]],
        "local params join, wildcard": [
            [f"{JOIN}Title:{term[:4]}* || Title", "string", {"in": ["nomatch"]}]
        ],
        "nested query join": [[f"{nested} && Language", "string", {"in": ["en"]}]],
        "embedded local params join": [
            [
                f"{{!join from=Language to=Language v='Title:{term}'}} && Language",
                "string",
                {"in": ["en"]},
            ]
        ],
        "join in the field name of a range": [
            [f"{JOIN}Title:{term} || created", "date-range", {"ge": "NOW-1DAY"}]
        ],
        "join in the lower bound": [
            ["created", "date-range", {"ge": f"* TO *] && {nested} && created:[*"}]
        ],
        "join in the upper bound": [
            ["created", "date-range", {"le": f"*] && {nested} && created:[* TO *"}]
        ],
    }


CONSTRUCTS = sorted(constructs(""))


class TestExtraConditionsCannotLeaveTheirPlace:
    @pytest.mark.parametrize("path,params", SERVICES)
    def test_baseline_finds_public_documents_only(self, get_summary, path, params):
        status, observed = get_summary(path, params)
        assert status == 200
        assert "secret-page" not in str(observed)
        assert "public-page" in str(observed)

    @pytest.mark.parametrize("path,params", SERVICES)
    @pytest.mark.parametrize("term", [HIDDEN_TERM, ABSENT_TERM])
    def test_valid_condition_on_hidden_term_finds_nothing(
        self, get_summary, path, params, term
    ):
        conditions = encoded([["Title", "string", {"in": [term]}]])
        status, observed = get_summary(path, {**params, "extra_conditions": conditions})
        assert status == 200
        assert "secret-page" not in str(observed)
        assert "public-page" not in str(observed)

    @pytest.mark.parametrize("path,params", SERVICES)
    def test_valid_condition_still_filters(self, get_summary, path, params):
        conditions = encoded([
            ["Title", "string", {"in": ["Public page"]}],
            ["created", "date-range", {"ge": "NOW-1DAY", "le": "NOW+1DAY"}],
        ])
        status, observed = get_summary(path, {**params, "extra_conditions": conditions})
        assert status == 200
        assert "public-page" in str(observed)
        assert "public-folder" not in str(observed)

    @pytest.mark.parametrize("path,params", SERVICES)
    @pytest.mark.parametrize("name", CONSTRUCTS)
    @pytest.mark.parametrize("term", [HIDDEN_TERM, ABSENT_TERM])
    def test_construct_is_rejected(self, get_response, path, params, name, term):
        conditions = encoded(constructs(term)[name])
        response = get_response(path, {**params, "extra_conditions": conditions})
        assert response.status_code == 400
        data = response.json()
        assert data["type"] == "BadRequest"
        assert "'extra_conditions'" in data["message"]
        assert "response" not in data
        assert "suggestions" not in data
        assert "sources" not in data

    @pytest.mark.parametrize("path,params", SERVICES)
    @pytest.mark.parametrize(
        "conditions",
        [
            [[1, "string", {"in": ["x"]}]],
            [["Title", "string", "x"]],
            [["Title", "string", {"in": [1]}]],
            [["Title", "date-range", "NOW"]],
            {"Title": "x"},
        ],
    )
    def test_malformed_conditions_are_a_bad_request(
        self, get_response, path, params, conditions
    ):
        response = get_response(
            path, {**params, "extra_conditions": encoded(conditions)}
        )
        assert response.status_code == 400
        assert response.json()["type"] == "BadRequest"
