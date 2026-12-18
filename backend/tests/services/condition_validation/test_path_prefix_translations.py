"""The translations of the path prefix, and the echo of the request.

With the multilingual option (the default) the @solr service searches
below the folder of the path prefix and below its translations. A
translation that the user may not view is no part of this, and nothing
of it is in the answer: Solr echoes the parameters of a request in its
answer, and the service does not pass them on.
"""

from kitconcept.solr.services.solr import SolrSearch
from plone.app.multilingual.manager import TranslationManager
from unittest import mock

import pytest


def page(doc_id: str, title: str, container: str = "", **kw) -> dict:
    return {
        "_container": container,
        "type": "Document",
        "id": doc_id,
        "title": title,
        **kw,
    }


@pytest.fixture(scope="class")
def contents() -> list:
    return [
        page("public-folder", "Public folder", _transitions=["publish"]),
        page(
            "inner-page",
            "Inner page",
            container="public-folder",
            _transitions=["publish"],
        ),
        # a translation that everybody may view
        page(
            "dossier-public",
            "Dossier public",
            language="fr",
            _translation_of="public-folder",
            _transitions=["publish"],
        ),
        page(
            "page-interieure",
            "Page interieure",
            container="dossier-public",
            language="fr",
            _transitions=["publish"],
        ),
        # a private translation, with a private page in it
        page(
            "geheimer-ordner",
            "Geheimer Ordner",
            language="de",
            _translation_of="public-folder",
        ),
        page(
            "innere-seite",
            "Innere Seite",
            container="geheimer-ordner",
            language="de",
        ),
    ]


VISIBLE = [
    "/plone/dossier-public",
    "/plone/dossier-public/page-interieure",
    "/plone/public-folder",
    "/plone/public-folder/inner-page",
]
HIDDEN = [
    "/plone/geheimer-ordner",
    "/plone/geheimer-ordner/innere-seite",
]
# Each of the forms of the path prefix, with what an anonymous user
# finds: the form with the slash at the end leaves out the folders.
PREFIXES = [
    ("/public-folder", VISIBLE),
    ("/public-folder/", [VISIBLE[1], VISIBLE[3]]),
    ("/dossier-public", VISIBLE),
    ("/dossier-public/", [VISIBLE[1], VISIBLE[3]]),
]


def found_paths(response) -> list:
    assert response.status_code == 200, response.text
    return sorted(doc["path_string"] for doc in response.json()["response"]["docs"])


class TestHiddenTranslation:
    def test_the_user_may_not_view_it(self, get_response):
        assert get_response("/geheimer-ordner", {}).status_code == 401

    @pytest.mark.parametrize("prefix,expected", PREFIXES)
    def test_anonymous_finds_the_visible_translations(
        self, get_response, prefix, expected
    ):
        response = get_response("/@solr", {"q": "", "path_prefix": prefix})
        assert found_paths(response) == expected

    @pytest.mark.parametrize("prefix,expected", PREFIXES)
    @pytest.mark.parametrize(
        "extra",
        [
            {},
            {"keep_full_solr_response": "true"},
            {"spellcheck": "true", "collate": "true"},
        ],
    )
    def test_nothing_of_the_hidden_translation_in_the_answer(
        self, get_response, prefix, expected, extra
    ):
        response = get_response("/@solr", {"q": "", "path_prefix": prefix, **extra})
        assert response.status_code == 200
        # the whole answer, not only the documents that are found
        assert "geheimer-ordner" not in response.text
        assert "innere-seite" not in response.text

    @pytest.mark.parametrize("prefix,expected", PREFIXES)
    def test_any_version_of_the_translation_manager(
        self, get_response, prefix, expected
    ):
        """Before 8.2.4 the translation manager gets the translations with
        the permissions of the user, and raises Unauthorized."""

        def get_translations(self):
            brains = self.pcatalog.unrestrictedSearchResults(TranslationGroup=self.tg)
            return {brain.Language: brain.getObject() for brain in brains}

        with mock.patch.object(
            TranslationManager, "get_translations", get_translations
        ):
            response = get_response("/@solr", {"q": "", "path_prefix": prefix})
        assert found_paths(response) == expected
        assert "geheimer-ordner" not in response.text

    def test_the_path_of_the_hidden_translation_finds_nothing(self, get_response):
        response = get_response("/@solr", {"q": "", "path_prefix": "/geheimer-ordner"})
        assert found_paths(response) == []
        assert "public-folder" not in response.text
        assert "dossier-public" not in response.text

    @pytest.mark.parametrize(
        "prefix", ["/public-folder", "/dossier-public", "/geheimer-ordner"]
    )
    def test_manager_finds_all_the_translations(self, site, manager_request, prefix):
        response = manager_request.get(
            "/@solr", params={"q": "", "path_prefix": prefix}
        )
        assert found_paths(response) == sorted(VISIBLE + HIDDEN)


class TestFilterOfTheSearch:
    """What the service sends to Solr as the filter of the path."""

    @pytest.fixture
    def filters(self):
        """Record the filters of the Solr queries of the service."""
        recorded = []
        search_solr = SolrSearch.search_solr

        def recording(self, query):
            recorded.extend(query["fq"])
            return search_solr(self, query)

        with mock.patch.object(SolrSearch, "search_solr", recording):
            yield recorded

    @pytest.mark.parametrize("prefix", ["/public-folder", "/dossier-public"])
    def test_anonymous(self, get_response, filters, prefix):
        get_response("/@solr", {"q": "", "path_prefix": prefix})
        assert (
            '(path_parents:"/plone/public-folder"'
            ' OR path_parents:"/plone/dossier-public")'
            in filters
            or '(path_parents:"/plone/dossier-public"'
            ' OR path_parents:"/plone/public-folder")'
            in filters
        )
        assert "geheimer-ordner" not in str(filters)

    def test_manager(self, site, manager_request, filters):
        manager_request.get("/@solr", params={"q": "", "path_prefix": "/public-folder"})
        (path_filter,) = [item for item in filters if "path_parents" in item]
        for name in ("public-folder", "dossier-public", "geheimer-ordner"):
            assert f'path_parents:"/plone/{name}"' in path_filter


class TestRequestIsNotEchoed:
    @pytest.mark.parametrize(
        "params",
        [
            {"q": ""},
            {"q": "folder"},
            {"q": "", "path_prefix": "/public-folder"},
            {"q": "", "path_prefix": "/public-folder", "is_multilingual": "false"},
            {"q": "", "keep_full_solr_response": "true"},
            {"q": "foldr", "spellcheck": "true", "collate": "true"},
        ],
    )
    def test_no_parameters_in_the_answer(self, get_response, params):
        response = get_response("/@solr", params)
        assert response.status_code == 200
        header = response.json()["responseHeader"]
        assert "params" not in header
        # the rest of the header of Solr is passed on
        assert header["status"] == 0
        assert "QTime" in header
        # no filter of the service is in the answer
        assert "allowedRolesAndUsers" not in response.text
        assert "path_parents" not in response.text
