from kitconcept.solr.services import solr_time_limit
from kitconcept.solr.services.solr_time_limit import check_time_limit
from kitconcept.solr.services.solr_time_limit import DEFAULT_TIME_ALLOWED
from kitconcept.solr.services.solr_time_limit import REGISTRY_TIME_ALLOWED
from kitconcept.solr.services.solr_time_limit import SearchTimeLimitExceeded
from kitconcept.solr.services.solr_time_limit import time_limit_params

import logging
import pytest


@pytest.fixture
def registry(monkeypatch):
    """Stand in for the registry of the site: a dict of record values."""
    records = {}
    monkeypatch.setattr(solr_time_limit, "queryUtility", lambda iface: records)
    return records


class TestTimeLimitParams:
    def test_default_is_thirty_seconds(self):
        assert DEFAULT_TIME_ALLOWED == 30000

    def test_no_registry(self, monkeypatch):
        monkeypatch.setattr(solr_time_limit, "queryUtility", lambda iface: None)
        assert time_limit_params() == {"timeAllowed": DEFAULT_TIME_ALLOWED}

    def test_record_is_missing(self, registry, caplog):
        with caplog.at_level(logging.WARNING, logger="kitconcept.solr"):
            assert time_limit_params() == {"timeAllowed": DEFAULT_TIME_ALLOWED}
        assert not caplog.records

    def test_record_has_no_value(self, registry, caplog):
        registry[REGISTRY_TIME_ALLOWED] = None
        with caplog.at_level(logging.WARNING, logger="kitconcept.solr"):
            assert time_limit_params() == {"timeAllowed": DEFAULT_TIME_ALLOWED}
        assert not caplog.records

    @pytest.mark.parametrize("value", [1, 2500, 10**12])
    def test_record_sets_the_limit(self, registry, value):
        registry[REGISTRY_TIME_ALLOWED] = value
        assert time_limit_params() == {"timeAllowed": value}

    @pytest.mark.parametrize("value", [0, -1, -10000, "2500", "soon", 1.5, True, []])
    def test_invalid_value_is_not_used(self, registry, caplog, value):
        """The limit cannot be switched off, whatever the record holds."""
        registry[REGISTRY_TIME_ALLOWED] = value
        with caplog.at_level(logging.WARNING, logger="kitconcept.solr"):
            assert time_limit_params() == {"timeAllowed": DEFAULT_TIME_ALLOWED}
        assert REGISTRY_TIME_ALLOWED in caplog.text


class TestCheckTimeLimit:
    @pytest.mark.parametrize(
        "header",
        [
            None,
            {},
            {"status": 0, "QTime": 3},
            {"status": 0, "partialResults": False},
        ],
    )
    def test_complete_response(self, header):
        check_time_limit(header)

    @pytest.mark.parametrize("value", [True, "omitted"])
    def test_partial_response(self, value):
        with pytest.raises(SearchTimeLimitExceeded):
            check_time_limit({"status": 0, "partialResults": value})
