"""The language of a request is a value of the language filter.

It is quoted, so it cannot be read as query syntax: a reserved word or
any other odd value is a language that no document has. It finds
nothing, and it is no error.
"""

import pytest


SERVICES = [
    ("/@solr", {"q": "vacation"}),
    ("/@solr-suggest", {"query": "public"}),
    ("/@rag-search", {"q": "How much vacation do I get?"}),
]

ODD_VALUES = [
    "AND",
    "OR",
    "NOT",
    "en AND",
    "AND en",
    "en OR de",
    "en de",
    "NOT de",
    'e"n',
    '"en"',
    'en" OR "de',
    "en\\",
    '\\"en\\"',
    'xx" OR Language:"en',
    "\\",
    '"',
    "*",
    "e?",
    "[en TO en]",
    "(en)",
]


def page(doc_id: str, title: str, text: str, language: str, **kw) -> dict:
    return {
        "_container": "",
        "type": "Document",
        "id": doc_id,
        "title": title,
        "language": language,
        "blocks": {"b1": {"@type": "slate", "plaintext": text}},
        "blocks_layout": {"items": ["b1"]},
        **kw,
    }


@pytest.fixture(scope="class")
def contents() -> list:
    return [
        page(
            "english-page",
            "Public english page",
            "Employees get 30 days of vacation per year.",
            "en",
            _transitions=["publish"],
        ),
        page(
            "german-page",
            "Public german page",
            "Vacation is called Urlaub.",
            "de",
            _transitions=["publish"],
        ),
        page(
            "secret-page",
            "Zanzibar merger plan",
            "The vacation budget pays for the takeover.",
            "en",
        ),
    ]


class TestLanguageFilter:
    @pytest.mark.parametrize("path,params", SERVICES)
    def test_no_language(self, get_summary, path, params):
        if path == "/@solr":
            # this service takes the multilingual option by default
            params = {**params, "is_multilingual": "false"}
        status, observed = get_summary(path, params)
        assert status == 200
        assert "english-page" in str(observed)
        assert "german-page" in str(observed)
        assert "secret-page" not in str(observed)

    @pytest.mark.parametrize("path,params", SERVICES)
    @pytest.mark.parametrize(
        "lang,found,not_found",
        [("en", "english-page", "german-page"), ("de", "german-page", "english-page")],
    )
    def test_language_code(self, get_summary, path, params, lang, found, not_found):
        status, observed = get_summary(path, {**params, "lang": lang})
        assert status == 200
        assert found in str(observed)
        assert not_found not in str(observed)
        assert "secret-page" not in str(observed)

    @pytest.mark.parametrize("path,params", SERVICES)
    @pytest.mark.parametrize("lang", ["EN", "e", "english", "en-us"])
    def test_language_code_is_matched_exactly(self, get_response, path, params, lang):
        self.assert_finds_nothing(get_response(path, {**params, "lang": lang}))

    @pytest.mark.parametrize("path,params", SERVICES)
    @pytest.mark.parametrize("lang", ODD_VALUES)
    def test_odd_value_finds_nothing_and_is_no_error(
        self, get_response, path, params, lang
    ):
        self.assert_finds_nothing(get_response(path, {**params, "lang": lang}))

    @staticmethod
    def assert_finds_nothing(response):
        assert response.status_code == 200
        data = response.json()
        assert not data.get("error")
        assert not data.get("error_code")
        assert not data.get("suggestions")
        assert not data.get("sources")
        assert not data.get("response", {}).get("docs")
