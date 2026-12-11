from kitconcept.solr.services.solr_utils import FacetConditions
from kitconcept.solr.services.solr_utils_extra import SolrExtraConditions
from kitconcept.solr.services.solr_validation import quoted
from zExceptions import BadRequest

import pytest


class TestQuoted:
    @pytest.mark.parametrize(
        "value,expected",
        [
            ("/plone/my-folder", '"/plone/my-folder"'),
            ("News Item", '"News Item"'),
            ("a:b (c) [d] {e} *?~^+-!&|/", '"a:b (c) [d] {e} *?~^+-!&|/"'),
            ('a"b', '"a\\"b"'),
            ("a\\b", '"a\\\\b"'),
            ('a\\"b', '"a\\\\\\"b"'),
            ('" || x:"y', '"\\" || x:\\"y"'),
            ("a\\", '"a\\\\"'),
            ("", '""'),
        ],
    )
    def test_quoted(self, value, expected):
        assert quoted(value) == expected


class TestForbiddenFieldNames:
    """allowedRolesAndUsers cannot be used in a condition of a request."""

    @pytest.mark.parametrize(
        "kind,condition",
        [("string", {"in": ["Anonymous"]}), ("date-range", {"ge": "a", "le": "z"})],
    )
    def test_extra_conditions(self, kind, condition):
        obj = SolrExtraConditions([["allowedRolesAndUsers", kind, condition]])
        with pytest.raises(BadRequest) as exc_info:
            obj.query_list()
        assert "cannot be used in a condition" in str(exc_info.value)

    @pytest.mark.parametrize("field", [{"c": {"Anonymous": True}}, {"p": "user"}, {}])
    def test_facet_conditions(self, field):
        with pytest.raises(BadRequest) as exc_info:
            FacetConditions({"allowedRolesAndUsers": field})
        assert "cannot be used in a condition" in str(exc_info.value)

    @pytest.mark.parametrize(
        "name", ["allowedrolesandusers", "allowedRolesAndUsers_x", "Creator"]
    )
    def test_other_names_pass(self, name):
        obj = SolrExtraConditions([[name, "string", {"in": ["x"]}]])
        assert obj.query_list() == [f'{name}:("x")']
        assert FacetConditions({name: {"c": {"x": True}}}).solr == f'({name}:"x")'
