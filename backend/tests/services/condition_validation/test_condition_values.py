"""Conditions with a valid looking field name and query syntax in the value.

Two cases:

- the magic field names of the Solr query parser (``_query_``,
  ``_val_``): their value is parsed as a query, whatever is escaped.
  They are rejected as field names.
- a field of the schema with a value that tries to leave its quotes.
  Such a condition is accepted, so the proof is in the results: a term
  that only the private document has and a term that no document has
  give the same answer, and neither finds a document.
"""

import base64
import json
import pytest


# A term of the private document, and one that no document has.
HIDDEN_TERM = "zanzibar"
ABSENT_TERM = "zanzibax"

SERVICES = [
    ("/@solr", {"q": ""}),
    ("/@solr", {"q": "vacation"}),
    ("/@solr-suggest", {"query": "public"}),
    ("/@rag-search", {"q": "How much vacation do I get?"}),
]
SOLR_QUERIES = [{"q": ""}, {"q": "vacation"}, {"q": "", "group_select": "1"}]

MAGIC_FIELD_NAMES = ["_query_", "_val_"]


def encoded(o) -> str:
    return base64.b64encode(json.dumps(o).encode("utf-8")).decode("ascii")


def values(term: str) -> dict:
    """Values that are query syntax, by name."""
    join = f"{{!join from=Language to=Language v='Title:{term}'}}"
    return {
        "local params join": join,
        "function with a join": f"{{!frange l=1}}exists(query({join}))",
        "field query": f"Title:{term}",
        "permission field query": "allowedRolesAndUsers:Anonymous",
        "closing quote, nested join": f'x" OR _query_:"{join}',
        "closing quote and parenthesis, nested join": f'x") OR _query_:("{join}',
        "closing quote and parenthesis, field query": f'x") OR (Title:{term}',
        "closing quote and parenthesis, all documents": 'x") OR (*:*',
        "escaped closing quote": f'x\\" OR Title:{term} OR "x',
        "backslash at the end": f"{term}\\",
        "backslash and closing quote at the end": f'{term}\\"',
        "term": term,
    }


VALUES = sorted(values(""))


class TestMagicFieldNamesAreRejected:
    @pytest.mark.parametrize("path,params", SERVICES)
    @pytest.mark.parametrize("field_name", MAGIC_FIELD_NAMES)
    @pytest.mark.parametrize("name", VALUES)
    @pytest.mark.parametrize("term", [HIDDEN_TERM, ABSENT_TERM])
    def test_extra_string_condition(
        self, get_response, path, params, field_name, name, term
    ):
        conditions = encoded([[field_name, "string", {"in": [values(term)[name]]}]])
        response = get_response(path, {**params, "extra_conditions": conditions})
        assert response.status_code == 400
        data = response.json()
        assert data["type"] == "BadRequest"
        assert "Invalid field name in 'extra_conditions'" in data["message"]

    @pytest.mark.parametrize("path,params", SERVICES)
    @pytest.mark.parametrize("field_name", MAGIC_FIELD_NAMES)
    @pytest.mark.parametrize(
        "condition", [{"ge": "NOW-1DAY"}, {"ge": "*", "le": "*"}, {}]
    )
    def test_extra_date_range_condition(
        self, get_response, path, params, field_name, condition
    ):
        conditions = encoded([[field_name, "date-range", condition]])
        response = get_response(path, {**params, "extra_conditions": conditions})
        assert response.status_code == 400
        assert response.json()["type"] == "BadRequest"

    @pytest.mark.parametrize("params", SOLR_QUERIES)
    @pytest.mark.parametrize("field_name", MAGIC_FIELD_NAMES)
    @pytest.mark.parametrize("name", VALUES)
    @pytest.mark.parametrize("term", [HIDDEN_TERM, ABSENT_TERM])
    def test_facet_condition(self, get_response, params, field_name, name, term):
        conditions = encoded({field_name: {"c": {values(term)[name]: True}}})
        response = get_response("/@solr", {**params, "facet_conditions": conditions})
        assert response.status_code == 400
        data = response.json()
        assert data["type"] == "BadRequest"
        assert "Invalid field name in 'facet_conditions'" in data["message"]


class TestValuesCannotLeaveTheirQuotes:
    """Accepted conditions: the proof is in the results."""

    def assert_nothing_found_for_both_terms(self, get_summary, path, params_for):
        observed = [
            get_summary(path, params_for(term)) for term in (HIDDEN_TERM, ABSENT_TERM)
        ]
        assert observed[0] == observed[1]
        status, found = observed[0]
        assert status == 200
        assert "-page" not in str(found)
        assert "public-" not in str(found)

    @pytest.mark.parametrize("path,params", SERVICES)
    @pytest.mark.parametrize("field_name", ["Title", "Subject", "portal_type"])
    @pytest.mark.parametrize("name", VALUES)
    def test_extra_string_condition(self, get_summary, path, params, field_name, name):
        self.assert_nothing_found_for_both_terms(
            get_summary,
            path,
            lambda term: {
                **params,
                "extra_conditions": encoded([
                    [field_name, "string", {"in": [values(term)[name]]}]
                ]),
            },
        )

    @pytest.mark.parametrize("params", SOLR_QUERIES)
    @pytest.mark.parametrize("field_name", ["Title", "Subject", "portal_type"])
    @pytest.mark.parametrize("name", VALUES)
    def test_facet_condition(self, get_summary, params, field_name, name):
        self.assert_nothing_found_for_both_terms(
            get_summary,
            "/@solr",
            lambda term: {
                **params,
                "facet_conditions": encoded({
                    field_name: {"c": {values(term)[name]: True}}
                }),
            },
        )

    @pytest.mark.parametrize("path,params", SERVICES)
    @pytest.mark.parametrize("name", VALUES)
    def test_value_next_to_a_matching_value(self, get_summary, path, params, name):
        # The other values of the condition still match: the public
        # page is found, with the same answer for both terms.
        observed = [
            get_summary(
                path,
                {
                    **params,
                    "extra_conditions": encoded([
                        ["Title", "string", {"in": [values(term)[name], "Public page"]}]
                    ]),
                },
            )
            for term in (HIDDEN_TERM, ABSENT_TERM)
        ]
        assert observed[0] == observed[1]
        status, found = observed[0]
        assert status == 200
        assert "public-page" in str(found)
        assert "secret-page" not in str(found)
        assert "public-folder" not in str(found)
