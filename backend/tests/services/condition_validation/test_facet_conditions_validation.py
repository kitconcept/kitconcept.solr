"""facet_conditions: a field name cannot leave its place.

Same proof as for extra_conditions: query syntax in the place of the
field name, once with a term that only the private document has and
once with a term that no document has.
"""

import base64
import json
import pytest


# A term of the private document, and one that no document has.
HIDDEN_TERM = "zanzibar"
ABSENT_TERM = "zanzibax"

SELECTED = {"c": {"en": True}}


def encoded(o) -> str:
    return base64.b64encode(json.dumps(o).encode("utf-8")).decode("ascii")


def constructs(term: str) -> dict:
    nested = f"_query_:\"{{!join from=Language to=Language v='Title:{term}'}}\""
    return {
        "local params in the tag": {
            f"x type=join from=Language to=Language v='Title:{term}'": SELECTED
        },
        "local params after the tag": {
            f"x}}{{!join from=Language to=Language v='Title:{term}'}}Language": SELECTED
        },
        "nested query join": {f"Language:en && {nested} && Language": SELECTED},
        "join, name of a facet parameter only": {
            f"x type=join from=Language to=Language v='Title:{term}'": {"p": "en"}
        },
    }


CONSTRUCTS = sorted(constructs(""))
QUERIES = [{"q": ""}, {"q": "vacation"}, {"q": "vacation", "group_select": "1"}]


class TestFacetConditionsCannotLeaveTheirPlace:
    @pytest.mark.parametrize("params", QUERIES)
    @pytest.mark.parametrize("term", [HIDDEN_TERM, ABSENT_TERM])
    def test_valid_condition_on_hidden_term_finds_nothing(
        self, get_summary, params, term
    ):
        conditions = encoded({"Title": {"c": {term: True}}})
        status, observed = get_summary(
            "/@solr", {**params, "facet_conditions": conditions}
        )
        assert status == 200
        assert "secret-page" not in str(observed)
        assert "public-page" not in str(observed)

    @pytest.mark.parametrize("params", QUERIES)
    def test_valid_condition_still_filters(self, get_summary, params):
        conditions = encoded({"Title": {"c": {"Public page": True}}})
        status, observed = get_summary(
            "/@solr", {**params, "facet_conditions": conditions}
        )
        assert status == 200
        assert "public-page" in str(observed)
        assert "public-folder" not in str(observed)

    @pytest.mark.parametrize("params", QUERIES)
    @pytest.mark.parametrize("name", CONSTRUCTS)
    @pytest.mark.parametrize("term", [HIDDEN_TERM, ABSENT_TERM])
    def test_construct_is_rejected(self, get_response, params, name, term):
        conditions = encoded(constructs(term)[name])
        response = get_response("/@solr", {**params, "facet_conditions": conditions})
        assert response.status_code == 400
        data = response.json()
        assert data["type"] == "BadRequest"
        assert "'facet_conditions'" in data["message"]
        assert "response" not in data

    @pytest.mark.parametrize(
        "conditions", [["Title"], {"Title": "x"}, {"Title": {"c": ["x"]}}]
    )
    def test_malformed_conditions_are_a_bad_request(self, get_response, conditions):
        response = get_response(
            "/@solr", {"q": "", "facet_conditions": encoded(conditions)}
        )
        assert response.status_code == 400
        assert response.json()["type"] == "BadRequest"
