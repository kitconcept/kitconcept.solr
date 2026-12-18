"""The services limit the time of their Solr queries.

They send ``timeAllowed``, and when Solr gives up a query at the limit
they report it instead of passing on a partial result.

The limit is a constant of the code. A site can set another value in
the registry, but cannot switch the limit off.
"""

from collective.solr.solr import SolrConnection
from kitconcept.solr.interfaces import IKitconceptSolrSettings
from kitconcept.solr.services.solr_time_limit import DEFAULT_TIME_ALLOWED
from kitconcept.solr.services.solr_time_limit import REGISTRY_TIME_ALLOWED
from kitconcept.solr.upgrades import update_registry_schema
from plone import api
from plone.app.registry.exportimport.handler import RegistryImporter
from plone.registry import field
from plone.registry import Record
from plone.registry.interfaces import IRegistry
from unittest import mock
from zope.component import getUtility

import io
import json
import logging
import pytest
import transaction
import urllib.parse


SERVICES = [
    ("/@solr", {"q": "vacation"}),
    ("/@solr-suggest", {"query": "public"}),
    ("/@rag-search", {"q": "How much vacation do I get?"}),
]

# What Solr answers when it gives up a query at the time limit: the
# documents found so far, no facet counts, no highlighting.
PARTIAL_HEADER = {
    "status": 0,
    "QTime": 30001,
    "partialResults": True,
    "partialResultsDetails": "Limits exceeded!",
}
PARTIAL_JSON = json.dumps({
    "responseHeader": PARTIAL_HEADER,
    "response": {
        "numFound": 1,
        "start": 0,
        "docs": [{"UID": "partial", "Title": "Partial", "path_string": "/plone/x"}],
    },
}).encode()
PARTIAL_XML = (
    b'<?xml version="1.0" encoding="UTF-8"?><response>'
    b'<lst name="responseHeader"><bool name="partialResults">true</bool>'
    b'<int name="status">0</int><int name="QTime">30001</int></lst>'
    b'<result name="response" numFound="1" start="0"><doc>'
    b'<str name="UID">partial#rag-0</str><str name="parent_uid">partial</str>'
    b'<str name="chunk_text">Partial</str></doc></result></response>'
)


@pytest.fixture
def sent_to_solr():
    """Record the parameters of the queries that are sent to Solr."""
    sent = []
    search = SolrConnection.search
    do_get = SolrConnection.doGet

    def recording_search(self, **params):
        sent.append({key: str(value) for key, value in params.items()})
        return search(self, **params)

    def recording_get(self, url, headers):
        query = urllib.parse.urlparse(url).query
        sent.append(dict(urllib.parse.parse_qsl(query)))
        return do_get(self, url, headers)

    with (
        mock.patch.object(SolrConnection, "search", recording_search),
        mock.patch.object(SolrConnection, "doGet", recording_get),
    ):
        yield sent


@pytest.fixture
def solr_gives_up():
    """Solr answers every query with a partial result."""

    def partial(self, *args, **params):
        is_json = params.get("wt") == "json" or (args and "suggest?" in args[0])
        return io.BytesIO(PARTIAL_JSON if is_json else PARTIAL_XML)

    with (
        mock.patch.object(SolrConnection, "search", partial),
        mock.patch.object(SolrConnection, "doGet", partial),
    ):
        yield


def registry_xml(value: str) -> bytes:
    """What a site writes into the registry XML of its profile."""
    return f"""<?xml version="1.0" encoding="utf-8"?>
<registry>
  <records interface="kitconcept.solr.interfaces.IKitconceptSolrSettings"
           prefix="kitconcept.solr">
    <value key="time_allowed">{value}</value>
  </records>
</registry>
""".encode()


class ImportContext:
    """The part of a GenericSetup import context that the importer uses."""

    def getLogger(self, name):
        return logging.getLogger(name)

    def shouldPurge(self):
        return False


def import_registry_xml(xml: bytes) -> None:
    RegistryImporter(getUtility(IRegistry), ImportContext()).importDocument(xml)


@pytest.fixture
def registry(site):
    """The registry of the site. Puts the record back as it was installed."""
    registry = getUtility(IRegistry)
    yield registry
    transaction.abort()
    if REGISTRY_TIME_ALLOWED in registry.records:
        del registry.records[REGISTRY_TIME_ALLOWED]
    registry.registerInterface(IKitconceptSolrSettings, prefix="kitconcept.solr")
    transaction.commit()


def assert_time_allowed(get_response, sent_to_solr, path, params, expected):
    del sent_to_solr[:]
    response = get_response(path, params)
    assert response.status_code == 200
    assert "public-page" in response.text
    assert sent_to_solr
    # every query, the follow-up queries of the AI search included
    for query in sent_to_solr:
        assert query["timeAllowed"] == str(expected)


class TestTimeLimitIsSent:
    def test_record_is_installed_without_a_value(self, registry):
        assert registry.records[REGISTRY_TIME_ALLOWED].value is None

    @pytest.mark.parametrize("path,params", SERVICES)
    def test_default_limit(self, get_response, sent_to_solr, path, params):
        assert_time_allowed(
            get_response, sent_to_solr, path, params, DEFAULT_TIME_ALLOWED
        )

    @pytest.mark.parametrize("path,params", SERVICES)
    @pytest.mark.parametrize("value", [2500, 10**12])
    def test_limit_from_the_registry(
        self, get_response, sent_to_solr, registry, path, params, value
    ):
        api.portal.set_registry_record(REGISTRY_TIME_ALLOWED, value)
        transaction.commit()
        assert_time_allowed(get_response, sent_to_solr, path, params, value)

    @pytest.mark.parametrize("path,params", SERVICES)
    def test_limit_from_the_registry_xml(
        self, get_response, sent_to_solr, registry, path, params
    ):
        import_registry_xml(registry_xml("2500"))
        transaction.commit()
        assert_time_allowed(get_response, sent_to_solr, path, params, 2500)


class TestTimeLimitCannotBeSwitchedOff:
    """0, a negative number or no number at all is never the limit."""

    @pytest.mark.parametrize("value", [0, -1, -10000, "2500", "soon", 1.5])
    def test_registry_does_not_store_the_value(self, registry, value):
        with pytest.raises(Exception) as excinfo:
            api.portal.set_registry_record(REGISTRY_TIME_ALLOWED, value)
        assert type(excinfo.value).__name__ in ("TooSmall", "WrongType")
        assert registry.records[REGISTRY_TIME_ALLOWED].value is None

    @pytest.mark.parametrize("value", ["0", "-1", "-10000", "soon", "1.5"])
    def test_registry_xml_is_not_imported(self, registry, value):
        with pytest.raises(Exception) as excinfo:
            import_registry_xml(registry_xml(value))
        assert type(excinfo.value).__name__ in ("TooSmall", "InvalidIntLiteral")
        assert registry.records[REGISTRY_TIME_ALLOWED].value is None

    @pytest.mark.parametrize("path,params", SERVICES)
    @pytest.mark.parametrize("value", [0, -1])
    def test_record_with_a_field_of_its_own(
        self, get_response, sent_to_solr, registry, caplog, path, params, value
    ):
        """A site can replace the record by one without the minimum.

        Its value is then not checked by the schema: the services do
        not use it.
        """
        registry.records[REGISTRY_TIME_ALLOWED] = Record(field.Int(), value)
        transaction.commit()
        with caplog.at_level(logging.WARNING, logger="kitconcept.solr"):
            assert_time_allowed(
                get_response, sent_to_solr, path, params, DEFAULT_TIME_ALLOWED
            )
        assert f"Ignoring invalid {REGISTRY_TIME_ALLOWED}" in caplog.text


class TestSiteWithoutTheRecord:
    """A site that was installed before the record was added."""

    @pytest.fixture
    def old_site(self, registry):
        del registry.records[REGISTRY_TIME_ALLOWED]
        transaction.commit()
        return registry

    @pytest.mark.parametrize("path,params", SERVICES)
    def test_default_limit(self, get_response, sent_to_solr, old_site, path, params):
        assert REGISTRY_TIME_ALLOWED not in old_site.records
        assert_time_allowed(
            get_response, sent_to_solr, path, params, DEFAULT_TIME_ALLOWED
        )

    def test_upgrade_step_adds_the_record(self, old_site):
        config = api.portal.get_registry_record("kitconcept.solr.config")
        update_registry_schema(None)
        assert old_site.records[REGISTRY_TIME_ALLOWED].value is None
        api.portal.set_registry_record(REGISTRY_TIME_ALLOWED, 2500)
        # the other records keep their values
        assert api.portal.get_registry_record("kitconcept.solr.config") == config
        assert api.portal.get_registry_record("kitconcept.solr.rag_enabled") is True


class TestTimeLimitIsHit:
    def test_solr(self, get_response, solr_gives_up):
        response = get_response("/@solr", {"q": "vacation"})
        assert response.status_code == 503
        assert response.json() == {
            "error": {
                "type": "SearchTimeLimitExceeded",
                "message": "The search took too long and was given up",
            }
        }

    def test_suggest(self, get_response, solr_gives_up):
        response = get_response("/@solr-suggest", {"query": "public"})
        assert response.status_code == 200
        assert response.json() == {
            "suggestions": [],
            "error": "The search took too long and was given up",
        }

    def test_rag_search(self, get_response, solr_gives_up):
        response = get_response("/@rag-search", {"q": "How much vacation do I get?"})
        assert response.status_code == 200
        assert response.json() == {
            "answer": None,
            "sources": [],
            "error": "The search took too long and was given up",
            "error_code": "search_timeout",
        }
