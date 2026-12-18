"""Request parameters cannot leave their place in the Solr query.

Same proof as for the conditions: query syntax in a parameter, once
with a term that only the private document has and once with a term
that no document has. Such a value is not an error: it is escaped, so
it is a language or a path that no document has.
"""

import pytest


# A term of the private document, and one that no document has.
HIDDEN_TERM = "zanzibar"
ABSENT_TERM = "zanzibax"

RAG = ("/@rag-search", {"q": "How much vacation do I get?"})
SUGGEST = ("/@solr-suggest", {"query": "public"})


def nested_join(term: str) -> str:
    return f"_query_:\"{{!join from=Language to=Language v='Title:{term}'}}\""


class RequestParameter:
    """A parameter of a service, and constructs that try to leave it."""

    path: str
    params: dict
    name: str
    # A valid value, a document it finds and one that it filters out
    valid: str
    found: str
    not_found: str

    def constructs(self, term: str) -> list[str]:
        raise NotImplementedError

    def test_valid_value(self, get_summary):
        status, observed = get_summary(
            self.path, {**self.params, self.name: self.valid}
        )
        assert status == 200
        assert self.found in str(observed)
        assert self.not_found not in str(observed)
        assert "secret-page" not in str(observed)

    @pytest.mark.parametrize("index", range(3))
    def test_hidden_term_cannot_be_told_from_absent_term(self, get_summary, index):
        observed = [
            get_summary(
                self.path, {**self.params, self.name: self.constructs(term)[index]}
            )
            for term in (HIDDEN_TERM, ABSENT_TERM)
        ]
        assert observed[0] == observed[1]

    @pytest.mark.parametrize("index", range(3))
    @pytest.mark.parametrize("term", [HIDDEN_TERM, ABSENT_TERM])
    def test_construct_finds_nothing_and_is_no_error(self, get_response, index, term):
        response = get_response(
            self.path, {**self.params, self.name: self.constructs(term)[index]}
        )
        assert response.status_code == 200
        data = response.json()
        assert not data.get("error")
        assert not data.get("suggestions")
        assert not data.get("sources")
        assert not data.get("response", {}).get("docs")


class TestRagSearchLanguage(RequestParameter):
    path, params = RAG
    name = "lang"
    valid = "en"
    found = "public-page"
    not_found = "secret-page"

    def constructs(self, term):
        return [
            f"en) && {nested_join(term)} && Language:(en",
            f"en) AND {nested_join(term)} AND Language:(en",
            f"en) || {{!join from=Language to=Language v='Title:{term}'}} || (en",
        ]


def path_constructs(term: str) -> list[str]:
    return [
        f'/public-folder" && {nested_join(term)} && path_parents:"/plone',
        f"/public-folder\" && {{!join from=Language to=Language v='Title:{term}'}}"
        ' && path_parents:"/plone',
        f'/public-folder\\" && {nested_join(term)} && path_parents:\\"/plone',
    ]


class TestSuggestPathPrefix(RequestParameter):
    path, params = SUGGEST
    name = "path_prefix"
    valid = "/public-folder"
    found = "public-folder"
    not_found = "public-page"

    def constructs(self, term):
        return path_constructs(term)


class TestRagSearchPathPrefix(RequestParameter):
    path, params = RAG
    name = "path_prefix"
    valid = "/public-folder"
    found = "public-folder"
    not_found = "public-page"

    def constructs(self, term):
        return path_constructs(term)


class TestSolrPathPrefix:
    """A path cannot be probed for existence through the @solr service.

    With the multilingual option (the default) the service looks up
    the folder at the path, to search its translations as well. A path
    that the user may not see is treated like one that does not exist.
    """

    QUERIES = ({"q": ""}, {"q": "vacation"})

    @pytest.mark.parametrize("params", QUERIES)
    @pytest.mark.parametrize("suffix", ["", "/"])
    def test_valid_path(self, get_summary, params, suffix):
        status, observed = get_summary(
            "/@solr", {**params, "path_prefix": "/public-folder" + suffix}
        )
        assert status == 200
        assert "inner-page" in str(observed)
        assert "public-page" not in str(observed)

    @pytest.mark.parametrize("params", QUERIES)
    @pytest.mark.parametrize("suffix", ["", "/", "/below", "/below/"])
    @pytest.mark.parametrize("multilingual", [None, "true", "false"])
    def test_hidden_path_cannot_be_told_from_absent_path(
        self, get_summary, params, suffix, multilingual
    ):
        if multilingual:
            params = {**params, "is_multilingual": multilingual}
        observed = [
            get_summary("/@solr", {**params, "path_prefix": f"/{doc_id}{suffix}"})
            for doc_id in ("secret-page", "absent-page")
        ]
        assert observed[0] == observed[1]
        status, found = observed[0]
        assert status == 200
        assert found[0] == 0

    @pytest.mark.parametrize(
        "path_prefix",
        [
            "/public-page/Title",
            "/public-page/@@view",
            "/@@plone",
            "/acl_users",
            "/public-page/../secret-page",
            "/..",
            "/../",
            "/../..",
            "/public-page/../..",
            "/aq_parent",
            "/aq_parent/aq_parent",
            "/public-page/aq_parent/aq_parent",
            "/aq_inner",
            "/++api++",
            "/++view++plone",
            "/++resource++plone-logo.svg",
            "/++nosuchnamespace++x",
            "/@@nosuchview",
            "/public-page/++view++view",
            "/portal_catalog",
            "/portal_catalog/searchResults",
            "/%",
            "/\x00",
            "/ ",
            "//",
            "/.",
            "/secret-page/Title",
            '/absent" || *:* || "',
        ],
    )
    def test_path_that_is_not_content_is_no_error(self, get_summary, path_prefix):
        status, observed = get_summary("/@solr", {"q": "", "path_prefix": path_prefix})
        assert status == 200
        assert "secret-page" not in str(observed)
