from kitconcept.solr.services.solr_utils_extra import SolrExtraConditions
from zExceptions import BadRequest

import base64
import json
import pytest


def encoded(o):
    return base64.b64encode(json.dumps(o).encode("utf-8")).decode("ascii")


class TestUtilsExtraConditionsSolr:
    def test_from_encoded_valid(self):
        raw = encoded([["start", "date-range", {"ge": "2021-02-01T00:00:00Z"}]])
        obj = SolrExtraConditions.from_encoded(raw)
        assert obj.config == [["start", "date-range", {"ge": "2021-02-01T00:00:00Z"}]]

    def test_from_encoded_invalid_base64(self):
        raw = "abcdabcd"  # multiple of 4
        obj = SolrExtraConditions.from_encoded(raw)
        assert obj.config == []

    def test_from_encoded_invalid_base64_2(self):
        raw = "invalid_base64"
        obj = SolrExtraConditions.from_encoded(raw)
        assert obj.config == []

    def test_create_ignores_error_unicode(self):
        c = SolrExtraConditions.from_encoded(
            base64.b64encode('{"foo": "Atommüll"}'.encode("latin1")).decode("ascii")
        )
        assert c.config == []

    def test_create_ignores_error_json(self):
        c = SolrExtraConditions.from_encoded(
            base64.b64encode(b'{"foo": what is this, surely not json?').decode("ascii")
        )
        assert c.config == []

    def test_from_encoded_none(self):
        obj = SolrExtraConditions.from_encoded(None)
        assert obj.config == []

    def test_query_list_ge(self):
        config = [["start", "date-range", {"ge": "2021-02-01T00:00:00Z"}]]
        obj = SolrExtraConditions(config)
        result = obj.query_list()
        assert result == ["start:[2021-02-01T00:00:00Z TO *]"]

    def test_query_list_le(self):
        config = [["start", "date-range", {"le": "2021-02-01T00:00:00Z"}]]
        obj = SolrExtraConditions(config)
        result = obj.query_list()
        assert result == ["start:[* TO 2021-02-01T00:00:00Z]"]

    def test_query_list_gr(self):
        config = [["start", "date-range", {"gr": "2021-02-01T00:00:00Z"}]]
        obj = SolrExtraConditions(config)
        result = obj.query_list()
        assert result == ["start:{2021-02-01T00:00:00Z TO *]"]

    def test_query_list_ls(self):
        config = [["start", "date-range", {"ls": "2021-02-01T00:00:00Z"}]]
        obj = SolrExtraConditions(config)
        result = obj.query_list()
        assert result == ["start:[* TO 2021-02-01T00:00:00Z}"]

    def test_query_list_ge_le(self):
        config = [
            [
                "start",
                "date-range",
                {"ge": "2021-02-01T00:00:00Z", "le": "2021-03-01T00:00:00Z"},
            ]
        ]
        obj = SolrExtraConditions(config)
        result = obj.query_list()
        assert result == ["start:[2021-02-01T00:00:00Z TO 2021-03-01T00:00:00Z]"]

    def test_query_list_invalid_keys(self):
        config = [["start", "date-range", {"invalid": "2021-02-01T00:00:00Z"}]]
        obj = SolrExtraConditions(config)
        with pytest.raises(BadRequest):
            obj.query_list()

    def test_query_list_invalid_condition_type(self):
        config = [["start", "invalid-type", {"ge": "2021-02-01T00:00:00Z"}]]
        obj = SolrExtraConditions(config)
        with pytest.raises(BadRequest):
            obj.query_list()

    def test_query_list_invalid_row_too_few_elements(self):
        config = [["start", "date-range"]]  # missing third element
        obj = SolrExtraConditions(config)
        with pytest.raises(BadRequest) as exc_info:
            obj.query_list()
        assert "Invalid extra condition row" in str(exc_info.value)

    def test_query_list_invalid_row_too_many_elements(self):
        config = [["start", "date-range", {"ge": "2021-02-01T00:00:00Z"}, "extra"]]
        obj = SolrExtraConditions(config)
        with pytest.raises(BadRequest) as exc_info:
            obj.query_list()
        assert "Invalid extra condition row" in str(exc_info.value)

    def test_query_list_invalid_row_not_iterable(self):
        config = [None]  # None is not iterable
        obj = SolrExtraConditions(config)
        with pytest.raises(BadRequest) as exc_info:
            obj.query_list()
        assert "Invalid extra condition row" in str(exc_info.value)

    def test_query_list_invalid_combination_1(self):
        config = [
            [
                "start",
                "date-range",
                {"ge": "2021-02-01T00:00:00Z", "gr": "2021-02-01T00:00:00Z"},
            ]
        ]
        obj = SolrExtraConditions(config)
        with pytest.raises(BadRequest):
            obj.query_list()

    def test_query_list_invalid_combination_2(self):
        config = [
            [
                "start",
                "date-range",
                {"le": "2021-02-01T00:00:00Z", "ls": "2021-02-01T00:00:00Z"},
            ]
        ]
        obj = SolrExtraConditions(config)
        with pytest.raises(BadRequest):
            obj.query_list()


class TestUtilsExtraConditionsString:
    def test_query_list_string_in_single_term(self):
        config = [["keywords", "string", {"in": ["term1"]}]]
        obj = SolrExtraConditions(config)
        result = obj.query_list()
        assert result == ['keywords:("term1")']

    def test_query_list_string_in_multiple_terms(self):
        config = [["keywords", "string", {"in": ["term1", "term2"]}]]
        obj = SolrExtraConditions(config)
        result = obj.query_list()
        assert result == ['keywords:("term1" OR "term2")']

    def test_query_list_string_in_term_with_space(self):
        # Exact values may contain spaces (e.g. portal_type
        # "News Item") - quoting keeps them one term.
        config = [["portal_type", "string", {"in": ["News Item"]}]]
        obj = SolrExtraConditions(config)
        result = obj.query_list()
        assert result == ['portal_type:("News Item")']

    def test_query_list_string_in_quote_escaped(self):
        config = [["keywords", "string", {"in": ['ter"m']}]]
        obj = SolrExtraConditions(config)
        result = obj.query_list()
        assert result == ['keywords:("ter\\"m")']

    def test_query_list_string_in_empty_term(self):
        config = [["keywords", "string", {"in": []}]]
        obj = SolrExtraConditions(config)
        result = obj.query_list()
        assert result == []

    def test_query_list_string_in_invalid_term_type(self):
        config = [["keywords", "string", {"in": "NotAList"}]]
        obj = SolrExtraConditions(config)
        with pytest.raises(BadRequest):
            obj.query_list()


class TestFromEncodedEmpty:
    def test_empty_string_means_no_conditions(self, caplog):
        # A bare extra_conditions= URL parameter (the results page URL
        # rewrite produces those) is not invalid input: no conditions,
        # and no warning logged.
        import logging

        with caplog.at_level(logging.WARNING, logger="kitconcept.solr"):
            conditions = SolrExtraConditions.from_encoded("")
        assert conditions.query_list() == []
        assert caplog.records == []

    def test_none_means_no_conditions(self):
        assert SolrExtraConditions.from_encoded(None).query_list() == []


# Field names a custom frontend may filter on: the fields are not known
# here, so every name Solr could hold has to pass.
VALID_FIELD_NAMES = [
    "Title",
    "portal_type",
    "review_state",
    "_version_",
    "_root_",
    "_text_",
    "_nest_path_",
    "_QUERY_",
    "_Val_",
    "_query",
    "query_",
    "attr_dc.title",
    "my-field",
    "field.sub-name_1",
    "2nd_field",
    "Straße_s",
    "名前",
    "and",
    "ORder",
]

# Not field names: each of them would change the structure of the
# filter query.
INVALID_FIELD_NAMES = [
    "{!join from=Language to=Language}Title",
    "{!tag=typefilter}Title",
    "{!significantTerms field=SearchableText}Title",
    "*:* || Title",
    "Title:x || Title",
    "_query_:\"{!join from=a to=b v='Title:x'}\" && Language",
    "x type=join from=a to=b v='Title:x'",
    "-Title",
    "+Title",
    "!Title",
    "(Title",
    "Title)",
    "Title^2",
    "Title~",
    "Title*",
    "Ti tle",
    "Title ",
    " Title",
    "Title\n",
    "Title\t",
    "a:b",
    "a/b",
    "a\\b",
    'a"b',
    "a'b",
    "$q",
    "a=b",
    ".Title",
    "",
    "AND",
    "OR",
    "NOT",
    # the magic field names of the query parser
    "_query_",
    "_val_",
    1,
    None,
    ["Title"],
    {"Title": 1},
]

VALID_RANGE_BOUNDS = [
    "2021-02-01T00:00:00Z",
    "2021-02-01T00:00:00.123Z",
    "NOW",
    "NOW-7DAYS",
    "NOW/DAY-1MONTH",
    "NOW/DAY+1DAY",
    "NOW/HOUR",
    "NOW+6MONTHS/DAY",
    "NOW-1YEAR+2MONTHS-3DAYS/DATE",
    "NOW-500MILLIS",
    "NOW+1MILLISECOND",
    "2021-02-01T00:00:00Z/DAY",
    "2021-02-01T00:00:00Z+6MONTHS/DAY",
    "-0009-01-01T00:00:00Z",
    "12021-02-01T00:00:00Z",
    "*",
    "42",
    "1.5",
    "-3",
]

INVALID_RANGE_BOUNDS = [
    "* TO *] && Title:x && created:[*",
    "x:y",
    "x",
    "now",
    "NOW-7days",
    "NOW-7",
    "NOW-DAY",
    "NOW/7DAYS",
    "NOW+1FORTNIGHT",
    "NOW*",
    "**",
    "2021-02-01",
    "2021-02-01T00:00:00",
    "2021-02-01T00:00:00+01:00",
    "2021-02-01 00:00:00Z",
    "1e5",
    "1.",
    "+3",
    "--3",
    "a",
    "* TO *] && _query_:\"{!join from=a to=b v='Title:x'}\" && created:[*",
    "NOW TO *]",
    "NOW ",
    "a b",
    "x]",
    "x}",
    "[x",
    "{x",
    '"x"',
    "(x)",
    "a||b",
    "a&&b",
    "NOW\n",
    "",
    5,
    None,
    ["NOW"],
]


class TestUtilsExtraConditionsFieldName:
    @pytest.mark.parametrize("name", VALID_FIELD_NAMES)
    def test_valid_field_name_string(self, name):
        obj = SolrExtraConditions([[name, "string", {"in": ["term1"]}]])
        assert obj.query_list() == [f'{name}:("term1")']

    @pytest.mark.parametrize("name", VALID_FIELD_NAMES)
    def test_valid_field_name_date_range(self, name):
        obj = SolrExtraConditions([[name, "date-range", {"ge": "NOW-7DAYS"}]])
        assert obj.query_list() == [f"{name}:[NOW-7DAYS TO *]"]

    @pytest.mark.parametrize("name", INVALID_FIELD_NAMES)
    @pytest.mark.parametrize(
        "kind,condition",
        [("string", {"in": ["term1"]}), ("date-range", {"ge": "NOW-7DAYS"})],
    )
    def test_invalid_field_name(self, name, kind, condition):
        obj = SolrExtraConditions([[name, kind, condition]])
        with pytest.raises(BadRequest) as exc_info:
            obj.query_list()
        assert "Invalid field name in 'extra_conditions'" in str(exc_info.value)

    def test_invalid_field_name_with_empty_terms(self):
        # The name is checked even if the row adds no filter.
        obj = SolrExtraConditions([["{!tag=typefilter}Title", "string", {"in": []}]])
        with pytest.raises(BadRequest):
            obj.query_list()


class TestUtilsExtraConditionsRangeBound:
    @pytest.mark.parametrize("key,left,right", [("ge", "[", "*]"), ("gr", "{", "*]")])
    @pytest.mark.parametrize("bound", VALID_RANGE_BOUNDS)
    def test_valid_lower_bound(self, bound, key, left, right):
        obj = SolrExtraConditions([["start", "date-range", {key: bound}]])
        assert obj.query_list() == [f"start:{left}{bound} TO {right}"]

    @pytest.mark.parametrize("key,right", [("le", "]"), ("ls", "}")])
    @pytest.mark.parametrize("bound", VALID_RANGE_BOUNDS)
    def test_valid_upper_bound(self, bound, key, right):
        obj = SolrExtraConditions([["start", "date-range", {key: bound}]])
        assert obj.query_list() == [f"start:[* TO {bound}{right}"]

    @pytest.mark.parametrize("key", ["ge", "gr", "le", "ls"])
    @pytest.mark.parametrize("bound", INVALID_RANGE_BOUNDS)
    def test_invalid_bound(self, bound, key):
        obj = SolrExtraConditions([["start", "date-range", {key: bound}]])
        with pytest.raises(BadRequest) as exc_info:
            obj.query_list()
        assert "Invalid range bound in 'extra_conditions'" in str(exc_info.value)


class TestUtilsExtraConditionsMalformed:
    """Malformed input is a BadRequest, not an unhandled error."""

    @pytest.mark.parametrize(
        "config",
        [
            {"start": "date-range"},
            "start",
            1,
            [["start", "string", "term1"]],
            [["start", "string", ["term1"]]],
            [["start", "string", None]],
            [["start", "date-range", "NOW"]],
            [["start", "date-range", None]],
            [["start", "string", {}]],
            [["start", "string", {"in": [1]}]],
            [["start", "string", {"in": [None]}]],
            [["start", "string", {"in": [["term1"]]}]],
            [["start", "string", {"in": ["term1", 2]}]],
            [["start", ["string"], {"in": ["term1"]}]],
            [["start", None, {"in": ["term1"]}]],
            ["abc"],
            [1],
        ],
    )
    def test_bad_request(self, config):
        obj = SolrExtraConditions(config)
        with pytest.raises(BadRequest):
            obj.query_list()

    def test_date_range_without_bounds(self):
        obj = SolrExtraConditions([["start", "date-range", {}]])
        assert obj.query_list() == ["start:[* TO *]"]
