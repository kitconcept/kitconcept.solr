"""The lookup of the path prefix of the @solr service.

With the multilingual option (the default) the service looks up the
folder at the path. A path that is wrong, or that the user may not
see, is nothing to report: the lookup finds nothing and writes no
error to the log. Whatever else the lookup raises is not passed on
either, but it is logged.
"""

from AccessControl.unauthorized import Unauthorized
from kitconcept.solr.services.solr import SolrSearch
from kitconcept.solr.services.solr import WRONG_PATH_ERRORS
from OFS.Traversable import Traversable
from unittest import mock
from ZODB.POSException import ConflictError
from zExceptions import Forbidden
from zExceptions import NotFound
from zExceptions import Unauthorized as ZUnauthorized

import logging
import pytest


# The path, and what its lookup raises for an anonymous user (None if
# the lookup finds something: it is then no content of the site).
WRONG_PATHS = [
    # a missing path
    ("/absent-page", KeyError),
    ("/absent-page/below", KeyError),
    # a missing path below an existing folder
    ("/public-folder/absent", KeyError),
    ("/public-folder/inner-page/absent", KeyError),
    # an empty name in the path
    ("/public-folder//inner-page", IndexError),
    # a view
    ("/public-folder/@@view", None),
    ("/public-folder/@@view/below", KeyError),
    ("/public-folder/@@nosuchview", AttributeError),
    ("/@@nosuchview", AttributeError),
    ("/++nosuchnamespace++x", AttributeError),
    ("/@solr", AttributeError),
    # a method name
    ("/public-folder/absolute_url", None),
    ("/public-folder/absolute_url/below", NotFound),
    ("/public-folder/manage_delObjects", Unauthorized),
    ("/manage_main", Unauthorized),
    # a folder that the user may not view
    ("/secret-page", Unauthorized),
    ("/secret-page/below", Unauthorized),
    ("/secret-page/@@view", Unauthorized),
    ("/secret-page/absolute_url", Unauthorized),
    # a name that starts with an underscore
    ("/_private", NotFound),
    ("/__class__", NotFound),
    ("/public-folder/_owner", NotFound),
    ("/public-folder/__dict__", NotFound),
    ("/secret-page/_owner", Unauthorized),
]


@pytest.fixture
def lookups():
    """Record what the lookup of each path raises."""
    raised = {}
    restricted_traverse = Traversable.restrictedTraverse

    def recording(self, path, *args, **kw):
        try:
            result = restricted_traverse(self, path, *args, **kw)
        except Exception as exc:
            raised[path] = type(exc)
            raise
        raised[path] = None
        return result

    with mock.patch.object(Traversable, "restrictedTraverse", recording):
        yield raised


def error_records(caplog) -> list:
    return [record for record in caplog.records if record.levelno >= logging.ERROR]


class TestWrongPathIsSilent:
    @pytest.mark.parametrize("path,raises", WRONG_PATHS)
    @pytest.mark.parametrize("suffix", ["", "/"])
    def test_no_error_and_nothing_in_the_log(
        self, get_response, lookups, caplog, path, raises, suffix
    ):
        with caplog.at_level(logging.DEBUG):
            response = get_response("/@solr", {"q": "", "path_prefix": path + suffix})
        assert response.status_code == 200
        # nothing is below any of these paths that the user may see,
        # and nothing of the hidden page is in what is found
        found = response.json()["response"]
        assert found["numFound"] == 0
        assert found["docs"] == []
        assert "secret-page" not in str(found)
        relative_path = path.lstrip("/") + suffix
        assert lookups[relative_path] is raises
        if raises is not None:
            assert issubclass(raises, WRONG_PATH_ERRORS)
        assert error_records(caplog) == []


class TestUnexpectedErrorIsLogged:
    @pytest.mark.parametrize("error", [RuntimeError, ValueError, TypeError])
    def test_normal_answer_and_an_error_in_the_log(self, get_summary, caplog, error):
        restricted_traverse = Traversable.restrictedTraverse

        def failing(self, path, *args, **kw):
            if path == "public-folder":
                raise error("boom")
            return restricted_traverse(self, path, *args, **kw)

        with (
            mock.patch.object(Traversable, "restrictedTraverse", failing),
            caplog.at_level(logging.DEBUG),
        ):
            failed = get_summary("/@solr", {"q": "", "path_prefix": "/public-folder"})
        # like a path that the lookup does not find: no error, and the
        # documents at the path as given
        status, (_, paths, _) = failed
        assert status == 200
        assert paths == ["/plone/public-folder", "/plone/public-folder/inner-page"]
        records = error_records(caplog)
        assert len(records) == 1
        assert records[0].name == "kitconcept.solr"
        assert "Unexpected error in the lookup of the path prefix" in (
            records[0].getMessage()
        )
        # with the traceback
        assert records[0].exc_info[0] is error


class TestTraverse:
    """The lookup itself, with a context that raises."""

    def service(self, error) -> SolrSearch:
        service = SolrSearch()
        service.context = mock.Mock()
        service.context.restrictedTraverse.side_effect = error
        return service

    def test_silent_errors(self):
        assert set(WRONG_PATH_ERRORS) >= {ZUnauthorized, Forbidden, NotFound, KeyError}
        assert issubclass(Unauthorized, ZUnauthorized)

    @pytest.mark.parametrize("error", WRONG_PATH_ERRORS)
    def test_wrong_path(self, caplog, error):
        with caplog.at_level(logging.DEBUG):
            assert self.service(error("x"))._traverse("x") is None
        assert caplog.records == []

    @pytest.mark.parametrize("error", [RuntimeError, ValueError, TypeError, OSError])
    def test_unexpected_error(self, caplog, error):
        with caplog.at_level(logging.DEBUG):
            assert self.service(error("boom"))._traverse("x") is None
        (record,) = caplog.records
        assert record.levelno == logging.ERROR
        assert record.exc_info[0] is error

    def test_conflict_error_is_not_caught(self):
        with pytest.raises(ConflictError):
            self.service(ConflictError())._traverse("x")
