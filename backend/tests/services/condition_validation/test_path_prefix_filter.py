"""The path filter of the @solr service.

The service filters by the path of a folder as one term (the field
path_parents holds the path of a document and of all its parents), not
by a prefix query. So a path matches the folder and what is below it
and nothing with a similar name, and a path of any length or with any
character is a path like any other: one that no document has.
"""

import pytest


def page(container: str, doc_id: str, language: str = "en", **kw) -> dict:
    return {
        "_container": container,
        "type": "Document",
        "id": doc_id,
        "title": f"Page {doc_id}",
        "language": language,
        "_transitions": ["publish"],
        **kw,
    }


@pytest.fixture(scope="class")
def contents() -> list:
    return [
        page("", "folder"),
        page("folder", "page-in-folder"),
        page("folder", "sub"),
        page("folder/sub", "deep-page"),
        # near misses of "folder"
        page("", "folder-x"),
        page("folder-x", "page-in-folder-x"),
        page("", "fold"),
        page("fold", "page-in-fold"),
        # the translation of "folder"
        page("", "folder-de", "de", _translation_of="folder"),
        page("folder-de", "seite", "de"),
    ]


FOLDER = "/plone/folder"
BELOW_FOLDER = [
    "/plone/folder/page-in-folder",
    "/plone/folder/sub",
    "/plone/folder/sub/deep-page",
]
FOLDER_DE = "/plone/folder-de"
BELOW_FOLDER_DE = ["/plone/folder-de/seite"]

MULTILINGUAL = [None, "true"]
ANY_MODE = [None, "true", "false"]

ODD_PATHS = [
    '/folder"',
    '/fol"der',
    "/folder\\",
    "/fol\\der",
    '/folder\\"',
    "/en AND",
    "/folder AND",
    "/AND",
    "/folder OR fold",
    "/NOT folder",
    '/folder" OR path_parents:"/plone/fold',
    '/x" OR "/plone/folder',
    "/folder*",
    "/folde?",
    "/folder x",
]


@pytest.fixture(scope="class")
def found(get_response):
    """The paths of the documents that a search below a path finds."""

    def func(path_prefix: str, multilingual: str | None = None) -> list[str]:
        params = {"q": "", "path_prefix": path_prefix}
        if multilingual:
            params["is_multilingual"] = multilingual
        response = get_response("/@solr", params)
        assert response.status_code == 200, response.text
        data = response.json()["response"]
        paths = sorted(doc["path_string"] for doc in data["docs"])
        assert data["numFound"] == len(paths)
        return paths

    return func


class TestFolderAndBelow:
    """Without a trailing slash: the folder and everything below it."""

    def test_folder(self, found):
        assert found("/folder", "false") == [FOLDER, *BELOW_FOLDER]

    def test_folder_with_its_translation(self, found):
        for multilingual in MULTILINGUAL:
            assert found("/folder", multilingual) == sorted([
                FOLDER,
                *BELOW_FOLDER,
                FOLDER_DE,
                *BELOW_FOLDER_DE,
            ])

    def test_translation_with_its_original(self, found):
        assert found("/folder-de") == found("/folder")
        assert found("/folder-de", "false") == [FOLDER_DE, *BELOW_FOLDER_DE]

    @pytest.mark.parametrize("multilingual", ANY_MODE)
    def test_subfolder(self, found, multilingual):
        assert found("/folder/sub", multilingual) == [
            "/plone/folder/sub",
            "/plone/folder/sub/deep-page",
        ]

    @pytest.mark.parametrize("multilingual", ANY_MODE)
    def test_page(self, found, multilingual):
        assert found("/folder/sub/deep-page", multilingual) == [
            "/plone/folder/sub/deep-page"
        ]


class TestBelowOnly:
    """With a trailing slash: what is below the folder, not the folder."""

    def test_folder(self, found):
        assert found("/folder/", "false") == BELOW_FOLDER

    def test_folder_with_its_translation(self, found):
        # two paths: the folder itself is left out for each of them
        for multilingual in MULTILINGUAL:
            assert found("/folder/", multilingual) == sorted([
                *BELOW_FOLDER,
                *BELOW_FOLDER_DE,
            ])

    def test_translation_with_its_original(self, found):
        assert found("/folder-de/") == found("/folder/")
        assert found("/folder-de/", "false") == BELOW_FOLDER_DE

    @pytest.mark.parametrize("multilingual", ANY_MODE)
    def test_subfolder(self, found, multilingual):
        assert found("/folder/sub/", multilingual) == ["/plone/folder/sub/deep-page"]

    @pytest.mark.parametrize("multilingual", ANY_MODE)
    def test_page_has_nothing_below(self, found, multilingual):
        assert found("/folder/sub/deep-page/", multilingual) == []


class TestNearMiss:
    """A path is matched as a whole, not as the beginning of a path."""

    @pytest.mark.parametrize("multilingual", ANY_MODE)
    def test_shorter_name(self, found, multilingual):
        assert found("/fold", multilingual) == [
            "/plone/fold",
            "/plone/fold/page-in-fold",
        ]
        assert found("/fold/", multilingual) == ["/plone/fold/page-in-fold"]

    @pytest.mark.parametrize("multilingual", ANY_MODE)
    def test_longer_name(self, found, multilingual):
        assert found("/folder-x", multilingual) == [
            "/plone/folder-x",
            "/plone/folder-x/page-in-folder-x",
        ]
        assert found("/folder-x/", multilingual) == ["/plone/folder-x/page-in-folder-x"]

    @pytest.mark.parametrize("multilingual", ANY_MODE)
    @pytest.mark.parametrize(
        "path_prefix",
        ["/folde", "/folder-", "/fol", "/f", "/folder/su", "/folder/page", "/older"],
    )
    @pytest.mark.parametrize("suffix", ["", "/"])
    def test_part_of_a_name_finds_nothing(
        self, found, multilingual, path_prefix, suffix
    ):
        assert found(path_prefix + suffix, multilingual) == []


class TestAnyPathIsAPath:
    """No path makes the search fail: it is a path that nothing has."""

    @pytest.mark.parametrize("multilingual", ANY_MODE)
    @pytest.mark.parametrize("size", [400, 1100, 2000, 20000])
    @pytest.mark.parametrize("suffix", ["", "/"])
    def test_long_path(self, found, multilingual, size, suffix):
        assert found("/" + "x" * size + suffix, multilingual) == []
        assert found("/folder/" + "x" * size + suffix, multilingual) == []

    @pytest.mark.parametrize("multilingual", ANY_MODE)
    @pytest.mark.parametrize("path_prefix", ODD_PATHS)
    @pytest.mark.parametrize("suffix", ["", "/"])
    def test_odd_path(self, found, multilingual, path_prefix, suffix):
        assert found(path_prefix + suffix, multilingual) == []
