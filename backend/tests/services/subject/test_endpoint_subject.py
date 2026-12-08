from urllib.parse import quote
from urllib.parse import urlencode

import base64
import json
import pytest


ALL = {"chemie", "both", "physik", "phrase", "special", "untagged"}

solr_config = {
    "fieldList": ["UID", "Title", "Type", "path_string"],
    "searchTabs": [
        {"label": "All", "filter": "Type(*)"},
        {
            "label": "Pages",
            "filter": "Type:(Page)",
            "facetFields": [{"name": "Subject", "label": "Keywords"}],
        },
        {"label": "News Items", "filter": 'Type:("News Item")'},
    ],
}


@pytest.fixture(scope="class")
def registry_config() -> dict:
    """Override registry configuration."""
    return {
        "collective.solr.active": 1,
        "kitconcept.solr.config": solr_config,
    }


def subject(*values: str) -> str:
    """The subject part of a query string."""
    return urlencode([("subject", value) for value in values], quote_via=quote)


class TestEndpointSubject:
    @pytest.fixture(autouse=True, scope="class")
    def _init(self, request, portal_with_content, manager_request):
        request.cls.api_session = manager_request

    def search(self, query: str) -> dict:
        response = self.api_session.get(f"/@solr?{query}")
        assert response.status_code == 200, response.text
        return response.json()

    def found(self, query: str) -> set[str]:
        docs = self.search(query)["response"]["docs"]
        return {doc["path_string"].removeprefix("/plone/") for doc in docs}

    def test_not_passed(self):
        assert self.found("q=topic") == ALL

    def test_single(self):
        assert self.found(f"q=topic&{subject('Chemie')}") == {"chemie", "both"}

    def test_without_search_term(self):
        """A tag link has no search term."""
        assert self.found(subject("Chemie")) == {"chemie", "both"}

    def test_narrows_search_term(self):
        assert self.found(f"q=three&{subject('Chemie')}") == set()
        assert self.found(f"q=two&{subject('Chemie')}") == {"both"}

    def test_multiple_values_are_ored(self):
        assert self.found(subject("Chemie", "Physik")) == {
            "chemie",
            "both",
            "physik",
        }

    def test_multiple_values_as_list(self):
        assert self.found("subject:list=Physik&subject:list=a%3Ab") == {
            "both",
            "physik",
            "special",
        }

    def test_value_is_case_sensitive(self):
        """Like the keyword index of the Plone catalog."""
        assert self.found(subject("chemie")) == set()

    def test_value_is_exact(self):
        assert self.found(subject("Chem")) == set()
        assert self.found(subject("Große")) == set()

    def test_unknown_value(self):
        assert self.found(subject("Biologie")) == set()

    def test_empty_value_does_not_filter(self):
        assert self.found("q=topic&subject=") == ALL
        assert self.found("q=topic&subject=&subject=") == ALL

    def test_empty_values_of_a_list_are_ignored(self):
        assert self.found("subject=&subject=Physik") == {"both", "physik"}

    @pytest.mark.parametrize(
        "value,expected",
        [
            ("Große Übersicht", {"phrase"}),
            ("R AND D", {"special"}),
            ('say "hi"', {"special"}),
            ("a:b", {"special"}),
            ("C++ & co #1", {"special"}),
            ("back\\slash", {"special"}),
            ("(1+1)*2?", {"special"}),
            ("100%", {"special"}),
            ("%26", {"special"}),
            ("a=b/c?d", {"special"}),
        ],
    )
    def test_special_characters(self, value: str, expected: set[str]):
        assert self.found(subject(value)) == expected

    @pytest.mark.parametrize(
        "value",
        [
            # Not a wildcard
            "*",
            "Chem*",
            "Chemi?",
            # No way out of the quoting
            'Chemie" OR Subject:"Physik',
            'x") OR Subject:("Physik',
            "x\\",
            # No operators
            "Chemie OR Physik",
            # Reserved words are not lowercased
            "R and D",
        ],
    )
    def test_value_is_no_query_syntax(self, value: str):
        assert self.found(subject(value)) == set()

    def test_tab_counts_follow_the_filter(self):
        data = self.search(subject("Physik"))
        assert data["facet_groups"] == [
            ["All", 2],
            ["Pages", 1],
            ["News Items", 1],
        ]
        assert data["response"]["numFound"] == 2

    def test_tab_counts_follow_the_filter_on_another_tab(self):
        data = self.search(f"group_select=1&{subject('Physik')}")
        assert data["facet_groups"] == [
            ["All", 2],
            ["Pages", 1],
            ["News Items", 1],
        ]
        assert self.found(f"group_select=1&{subject('Physik')}") == {"both"}

    def test_facet_counts_follow_the_filter(self):
        data = self.search(f"group_select=1&{subject('Physik')}")
        assert data["facet_fields"] == [
            [
                {"name": "Subject", "label": "Keywords"},
                [["Chemie", 1], ["Physik", 1]],
            ],
        ]

    def test_anded_with_extra_conditions(self):
        """The parameter and an extra condition on the same field both apply."""
        rows = [["Subject", "string", {"in": ["Physik"]}]]
        extra = base64.b64encode(json.dumps(rows).encode()).decode()
        assert self.found(f"extra_conditions={extra}") == {"both", "physik"}
        assert self.found(f"{subject('Chemie')}&extra_conditions={extra}") == {"both"}


class TestEndpointSubjectStringOrList:
    """Parallel to TestEndpointPortalTypeStringOrList."""

    @pytest.fixture(autouse=True, scope="class")
    def _init(self, request, portal_with_content, manager_request):
        request.cls.api_session = manager_request

    def found(self, query: str) -> set[str]:
        response = self.api_session.get(f"/@solr?{query}")
        assert response.status_code == 200, response.text
        docs = response.json()["response"]["docs"]
        return {doc["path_string"].removeprefix("/plone/") for doc in docs}

    def test_string(self):
        assert self.found("subject=Physik") == {"both", "physik"}

    def test_list(self):
        assert self.found("subject:list=Physik") == {"both", "physik"}

    def test_string_and_list_give_the_same_result(self):
        assert self.found("subject=Physik") == self.found("subject:list=Physik")

    def test_empty_item_of_a_list_is_ignored(self):
        assert self.found("q=topic") == ALL
        assert self.found("q=topic&subject:list=") == ALL
        assert self.found("q=topic&subject:list=&subject:list=Physik") == {
            "both",
            "physik",
        }

    def test_non_string_is_a_bad_request(self):
        response = self.api_session.get("/@solr?subject.a:record=Physik")
        assert response.status_code == 400
        assert response.json()["message"] == (
            "Property 'subject' must be a string or a list of strings, if specified"
        )
