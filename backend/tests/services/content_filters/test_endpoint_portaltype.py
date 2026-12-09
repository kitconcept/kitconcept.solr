import pytest


class TestEndpointPortalType:
    @pytest.fixture(autouse=True, scope="class")
    def _init(self, request, portal_with_content, manager_request):
        request.cls.portal = portal_with_content
        response = manager_request.get(request.cls.url)
        request.cls.data = response.json()


class TestEndpointPortalTypeNotPassed(TestEndpointPortalType):
    url = "/@solr?q=news"

    @pytest.mark.parametrize(
        "path,expected",
        [
            ("/plone/redandblue", False),
            ("/plone/news1", True),
            ("/plone/news2", True),
            ("/plone/news3", True),
            ("/plone/blue", True),
        ],
    )
    def test_paths(self, all_path_string, path: str, expected: bool):
        path_strings = all_path_string(self.data)
        assert (path in path_strings) is expected


class TestEndpointPortalTypeSingle(TestEndpointPortalType):
    url = "/@solr?q=blue&portal_type:list=News Item"

    @pytest.mark.parametrize(
        "path,expected",
        [
            ("/plone/redandblue", False),
            ("/plone/news1", False),
            ("/plone/news2", False),
            ("/plone/news3", False),
            ("/plone/blue", True),
        ],
    )
    def test_paths(self, all_path_string, path: str, expected: bool):
        path_strings = all_path_string(self.data)
        assert (path in path_strings) is expected


class TestEndpointPortalTypeMultiple(TestEndpointPortalType):
    url = "/@solr?q=blue&portal_type:list=News Item&portal_type:list=Page"

    @pytest.mark.parametrize(
        "path,expected",
        [
            ("/plone/redandblue", False),
            ("/plone/news1", False),
            ("/plone/news2", False),
            ("/plone/news3", False),
            ("/plone/blue", True),
        ],
    )
    def test_paths(self, all_path_string, path: str, expected: bool):
        path_strings = all_path_string(self.data)
        assert (path in path_strings) is expected


class TestEndpointPortalTypeMultipleWithSpace(TestEndpointPortalType):
    url = "/@solr?q=blue&portal_type:list=News Item&portal_type:list=News%20Item"

    @pytest.mark.parametrize(
        "path,expected",
        [
            ("/plone/redandblue", False),
            ("/plone/news1", False),
            ("/plone/news2", False),
            ("/plone/news3", False),
            ("/plone/blue", True),
        ],
    )
    def test_paths(self, all_path_string, path: str, expected: bool):
        path_strings = all_path_string(self.data)
        assert (path in path_strings) is expected


class TestEndpointPortalTypeStringOrList:
    """Parallel to TestEndpointSubjectStringOrList."""

    @pytest.fixture(autouse=True, scope="class")
    def _init(self, request, portal_with_content, manager_request):
        request.cls.api_session = manager_request

    def found(self, query: str) -> set[str]:
        response = self.api_session.get(f"/@solr?{query}")
        assert response.status_code == 200, response.text
        docs = response.json()["response"]["docs"]
        return {doc["path_string"].removeprefix("/plone/") for doc in docs}

    def test_string(self):
        assert self.found("portal_type=Page") == {"redandblue"}

    def test_list(self):
        assert self.found("portal_type:list=Page") == {"redandblue"}

    def test_string_and_list_give_the_same_result(self):
        assert self.found("portal_type=Page") == self.found("portal_type:list=Page")

    def test_empty_item_of_a_list_is_ignored(self):
        """It used to be a filter on the empty value, which found nothing."""
        both_types = {"news1", "news2", "news3", "redandblue", "blue"}
        assert self.found("q=news title") == both_types
        assert self.found("q=news title&portal_type:list=") == both_types
        assert self.found("q=news title&portal_type:list=&portal_type:list=Page") == {
            "redandblue"
        }

    def test_string_is_one_value(self):
        """A plain string is the one type of that name, as in the Plone API.

        It used to be read character by character (`Type:("N" OR "e" OR
        "w" ...)`), which found nothing.
        """
        assert self.found("q=blue&portal_type=News Item") == {"blue"}
        assert self.found("portal_type=News Item") == {
            "news1",
            "news2",
            "news3",
            "blue",
        }

    def test_non_string_is_a_bad_request(self):
        response = self.api_session.get("/@solr?portal_type.a:record=Page")
        assert response.status_code == 400
        assert response.json()["message"] == (
            "Property 'portal_type' must be a string or a list of strings, if specified"
        )
