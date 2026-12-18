"""The input specification of ``extra_conditions``, ``facet_conditions``
and ``sort``.

This is the specification of what the parameters accept. The two
conditions parameters are base64 encoded JSON; ``sort`` is described
in its own section at the end. A value is either accepted, and then the filters
it gives are listed here exactly, or it is refused with a
``400 Bad Request``. A change of an expectation in this module is a
change of the public interface of the search services.

Two levels:

- the classes that read the parameters (``SolrExtraConditions`` and
  ``FacetConditions``): the exact filters for accepted input,
  ``BadRequest`` for refused input;
- the ``@solr`` service over HTTP, for a representative subset: 200 or
  400.

A payload that is meaningful for both parameters is given to both.

What is accepted here is accepted by the service. Solr can still
reject it, when it does not fit the schema (a field that the schema
does not have, a number as the bound of a date field): the service
then answers with a 400 as well, with a message of its own. So the
accepted input of the service level uses fields of the schema.
"""

from kitconcept.solr.services.solr_utils import FACET_KEY_SELECTED
from kitconcept.solr.services.solr_utils import FacetConditions
from kitconcept.solr.services.solr_utils_extra import SolrExtraConditions
from kitconcept.solr.services.solr_validation import validate_sort
from collective.solr.solr import SolrConnection
from unittest import mock
from zExceptions import BadRequest

import base64
import json
import logging
import pytest


def encoded(value) -> str:
    """A value as a client sends it: base64 encoded JSON."""
    return base64.b64encode(json.dumps(value).encode("utf-8")).decode("ascii")


def extra_filters(raw: str | None) -> list[str]:
    """The filter queries of an extra_conditions parameter."""
    return SolrExtraConditions.from_encoded(raw).query_list()


def facet_filters(raw: str | None) -> list[str]:
    """The filter queries of a facet_conditions parameter."""
    return FacetConditions.from_encoded(raw).field_conditions_solr


NO_FILTER = "no filter"
REFUSED = "refused"


# --- Table 1: ways to say "no conditions" ---------------------------------
#
# name, the raw value of the parameter, and the answer for
# extra_conditions and for facet_conditions. extra_conditions is a
# list and facet_conditions is an object: the empty value of the one
# is refused by the other.

NO_CONDITIONS = [
    ("parameter absent", None, NO_FILTER, NO_FILTER),
    ("empty parameter", "", NO_FILTER, NO_FILTER),
    ("not base64", "!!!", NO_FILTER, NO_FILTER),
    (
        "base64 of text that is not JSON",
        base64.b64encode(b"not json").decode("ascii"),
        NO_FILTER,
        NO_FILTER,
    ),
    ("[]", encoded([]), NO_FILTER, REFUSED),
    ("{}", encoded({}), REFUSED, NO_FILTER),
    ('""', encoded(""), REFUSED, REFUSED),
    ("null", encoded(None), REFUSED, REFUSED),
    ("false", encoded(False), REFUSED, REFUSED),
    ("0", encoded(0), REFUSED, REFUSED),
]

# The values that are ignored with a warning in the log
IGNORED_WITH_WARNING = ["not base64", "base64 of text that is not JSON"]


# --- Table 2: field names --------------------------------------------------
#
# The same answer for both parameters: as the field of a row of
# extra_conditions, and as a key of facet_conditions.

FIELD_NAMES_ACCEPTED = [
    "Subject",
    "effective",
    "portal_type",
    "path_depth",
    "getObjSize",
    "sortable_title",
    "my_field",
    "taxonomy_topic",
    "event_type",
    "my.field-x",
    # a letter that is not ASCII
    "Straße",
    # any word character may be the first one: a digit, an underscore
    "1field",
    "_field",
    "9",
    "_",
    # the reserved words and the magic field names are matched as
    # they are spelled
    "and",
    "_QUERY_",
]

FIELD_NAMES_REFUSED = [
    " Subject",
    "Subject ",
    "my field",
    "",
    # the magic field names of the query parser
    "_query_",
    "_val_",
    # the permission field
    "allowedRolesAndUsers",
    # the operators of the query syntax
    "AND",
    "OR",
    "NOT",
    # characters of the query syntax
    "my:field",
    "my{field",
    "my}field",
    'my"field',
    # a dot or a hyphen cannot be the first character
    ".field",
    "-field",
]

# Only for extra_conditions: the key of a JSON object is always a string.
FIELD_NAMES_NOT_A_STRING = [5, None, ["Subject"]]

# The fields of the schema among the accepted names, for the service level
SCHEMA_FIELD_NAMES = ["Subject", "portal_type", "sortable_title"]


def row_for_field(name) -> list:
    return [[name, "string", {"in": ["a"]}]]


def facet_for_field(name: str) -> dict:
    return {name: {FACET_KEY_SELECTED: {"a": True}}}


# --- Table 3: the rows of extra_conditions ---------------------------------

FROM = "2021-01-01T00:00:00Z"
UNTIL = "2021-12-31T00:00:00Z"

# name, the decoded value of the parameter, the filter queries
ROWS_ACCEPTED = [
    (
        "date range with both bounds",
        [["effective", "date-range", {"ge": FROM, "le": UNTIL}]],
        [f"effective:[{FROM} TO {UNTIL}]"],
    ),
    (
        "date range with a lower bound",
        [["effective", "date-range", {"ge": FROM}]],
        [f"effective:[{FROM} TO *]"],
    ),
    (
        "date range with an upper bound",
        [["effective", "date-range", {"le": UNTIL}]],
        [f"effective:[* TO {UNTIL}]"],
    ),
    (
        "date range with exclusive bounds",
        [["effective", "date-range", {"gr": FROM, "ls": UNTIL}]],
        [f"effective:{{{FROM} TO {UNTIL}}}"],
    ),
    (
        "date range with an exclusive lower bound",
        [["effective", "date-range", {"gr": FROM}]],
        [f"effective:{{{FROM} TO *]"],
    ),
    (
        "date range with an exclusive upper bound",
        [["effective", "date-range", {"ls": UNTIL}]],
        [f"effective:[* TO {UNTIL}}}"],
    ),
    (
        "date range with an inclusive and an exclusive bound",
        [["effective", "date-range", {"ge": FROM, "ls": UNTIL}]],
        [f"effective:[{FROM} TO {UNTIL}}}"],
    ),
    (
        "date range without bounds",
        [["effective", "date-range", {}]],
        ["effective:[* TO *]"],
    ),
    (
        "a date range with both bounds and a list of keywords",
        [
            ["effective", "date-range", {"ge": FROM, "le": UNTIL}],
            ["Subject", "string", {"in": ["a", "b"]}],
        ],
        [f"effective:[{FROM} TO {UNTIL}]", 'Subject:("a" OR "b")'],
    ),
    (
        "two date ranges and a list of keywords, in the order of the rows",
        [
            ["Subject", "string", {"in": ["a"]}],
            ["end", "date-range", {"ge": "NOW"}],
            ["effective", "date-range", {"le": "NOW"}],
        ],
        ['Subject:("a")', "end:[NOW TO *]", "effective:[* TO NOW]"],
    ),
    (
        "string with one term",
        [["Subject", "string", {"in": ["a"]}]],
        ['Subject:("a")'],
    ),
    (
        "string with two terms",
        [["Subject", "string", {"in": ["a", "b"]}]],
        ['Subject:("a" OR "b")'],
    ),
    (
        "term with a space",
        [["portal_type", "string", {"in": ["News Item"]}]],
        ['portal_type:("News Item")'],
    ),
    (
        "term with a quote",
        [["Subject", "string", {"in": ['say "hi"']}]],
        ['Subject:("say \\"hi\\"")'],
    ),
    (
        "term with an umlaut",
        [["Subject", "string", {"in": ["Müll"]}]],
        ['Subject:("Müll")'],
    ),
    (
        # the reserved word is lowercased
        "term with an uppercase reserved word",
        [["Subject", "string", {"in": ["Research AND Development"]}]],
        ['Subject:("Research and Development")'],
    ),
    (
        "string with an empty list of terms: no filter for the row",
        [["Subject", "string", {"in": []}]],
        [],
    ),
    (
        "string with an empty list of terms, and another row",
        [
            ["Subject", "string", {"in": []}],
            ["end", "date-range", {"ge": "NOW"}],
        ],
        ["end:[NOW TO *]"],
    ),
]

# name, the decoded value of the parameter
ROWS_REFUSED = [
    ("string without in", [["Subject", "string", {}]]),
    ("in that is a string", [["Subject", "string", {"in": "a"}]]),
    ("terms that are numbers", [["Subject", "string", {"in": [1, 2]}]]),
    ("a term that is null", [["Subject", "string", {"in": ["a", None]}]]),
    ("string with an unknown key", [["Subject", "string", {"in": ["a"], "x": 1}]]),
    ("condition that is null", [["Subject", "string", None]]),
    ("condition that is a list", [["Subject", "string", ["a"]]]),
    ("date range condition that is null", [["effective", "date-range", None]]),
    ("date range condition that is a list", [["effective", "date-range", []]]),
    ("unknown kind", [["Subject", "regex", {"in": ["a"]}]]),
    ("kind in another case", [["Subject", "String", {"in": ["a"]}]]),
    ("row with 2 elements", [["Subject", "string"]]),
    ("row with 4 elements", [["Subject", "string", {"in": ["a"]}, "x"]]),
    ("row with no element", [[]]),
    ("row that is a string", ["Subject"]),
    ("row that is an object", [{"Subject": "a"}]),
    ("row that is null", [None]),
    ("a single row instead of a list of rows", ["Subject", "string", {"in": ["a"]}]),
    (
        "date range with ge and gr",
        [["effective", "date-range", {"ge": FROM, "gr": FROM}]],
    ),
    (
        "date range with le and ls",
        [["effective", "date-range", {"le": UNTIL, "ls": UNTIL}]],
    ),
    ("date range with an unknown key", [["effective", "date-range", {"eq": FROM}]]),
]


# --- Table 4: the bounds of a range ----------------------------------------

DATE_BOUNDS_ACCEPTED = [
    "2021-01-01T00:00:00Z",
    "2021-01-01T00:00:00.000Z",
    "2021-01-01T00:00:00.123456Z",
    "12021-01-01T00:00:00Z",
    "-0001-01-01T00:00:00Z",
    "NOW",
    "NOW/DAY",
    "NOW-7DAYS",
    "NOW-7DAY",
    "NOW+1MONTH/DAY",
    "NOW/DAY+1DAY",
    "NOW-500MILLIS",
    "NOW/DATE",
    "2021-01-01T00:00:00Z/DAY",
    "2021-01-01T00:00:00Z+6MONTHS",
    "*",
]

NUMBER_BOUNDS_ACCEPTED = ["3", "-3", "0", "03", "3.5"]

# Whole numbers: the bounds of a field of the schema that holds them
WHOLE_NUMBER_BOUNDS = ["3", "-3", "0", "03"]

BOUNDS_REFUSED = [
    # a date needs the time and the Z
    "2021-01-01T00:00:00",
    "2021-01-01T00:00:00+01:00",
    "2021-01-01",
    "2021-01",
    # date math in another spelling
    "now",
    "NOW-1WEEK",
    "NOW - 1DAY",
    "NOW/",
    "NOW-7",
    # no number
    "1e3",
    "3.",
    ".5",
    "",
    # more than one bound
    "* TO *",
    "NOW TO NOW",
    "NOW TO NOW] OR Subject:[* ",
    # Solr itself would accept these. They are refused on purpose: the
    # service only passes on the forms that are listed as accepted.
    " NOW",
    "NOW ",
    '"2021-01-01T00:00:00Z"',
    "+3",
    "2021-1-1T0:0:0Z",
    "a",
]

# A bound is a string: a number is written as one
BOUNDS_NOT_A_STRING = [3, 3.5, None, True, ["NOW"]]


def row_for_bound(bound, field: str = "effective") -> list:
    return [[field, "date-range", {"ge": bound}]]


# --- Table 5: the values of facet_conditions for a field -------------------
#
# The limits of the values of a facet: 5 are shown (6 are asked for, to
# know that there are more), 100 with "show more"; the query asks for
# twice as many.

LESS = 6
MORE = 100

# name, the decoded value of the parameter, the filter queries, the
# "contains" parameters, and the limit for each field of FACET_FIELDS
FACET_FIELDS = ["my_field", "event_type", "taxonomy_topic", "Subject"]
NO_MORE = dict.fromkeys(FACET_FIELDS, LESS)
FACET_FIELD_DEFINITIONS = [{"name": name} for name in FACET_FIELDS]

FACETS_ACCEPTED = [
    (
        "selected values",
        {"my_field": {"c": {"a": True, "b": True}}},
        ['{!tag=cf_my_field}(my_field:"a") OR (my_field:"b")'],
        {},
        NO_MORE,
    ),
    (
        "an unselected value: no filter",
        {"my_field": {"c": {"a": False}}},
        [],
        {},
        NO_MORE,
    ),
    (
        "a selected and an unselected value",
        {"my_field": {"c": {"a": True, "b": False}}},
        ['{!tag=cf_my_field}(my_field:"a")'],
        {},
        NO_MORE,
    ),
    (
        "a value with a space and one with a quote",
        {"my_field": {"c": {"News Item": True, 'say "hi"': True}}},
        ['{!tag=cf_my_field}(my_field:"News Item") OR (my_field:"say \\"hi\\"")'],
        {},
        NO_MORE,
    ),
    (
        "show more only",
        {"my_field": {"m": True}},
        [],
        {},
        {**NO_MORE, "my_field": MORE},
    ),
    (
        "show more switched off",
        {"my_field": {"m": False}},
        [],
        {},
        NO_MORE,
    ),
    (
        "the text of the filter box only",
        {"my_field": {"p": "ab"}},
        [],
        {"f.my_field.facet.contains": "ab"},
        NO_MORE,
    ),
    (
        "an empty text of the filter box",
        {"my_field": {"p": ""}},
        [],
        {},
        NO_MORE,
    ),
    (
        "all three keys",
        {"my_field": {"c": {"a": True}, "p": "ab", "m": True}},
        ['{!tag=cf_my_field}(my_field:"a")'],
        {"f.my_field.facet.contains": "ab"},
        {**NO_MORE, "my_field": MORE},
    ),
    (
        "a field without keys",
        {"my_field": {}},
        [],
        {},
        NO_MORE,
    ),
    (
        "no selected values, and show more",
        {"my_field": {"c": {}, "m": True}},
        [],
        {},
        {**NO_MORE, "my_field": MORE},
    ),
    (
        "several fields, each with selected values and show more",
        {
            "my_field": {"c": {"a": True}, "m": True},
            "event_type": {"c": {"x": True, "y": True}, "m": False},
            "taxonomy_topic": {"c": {"z": True}, "m": True},
        },
        [
            '{!tag=cf_my_field}(my_field:"a")',
            '{!tag=cf_event_type}(event_type:"x") OR (event_type:"y")',
            '{!tag=cf_taxonomy_topic}(taxonomy_topic:"z")',
        ],
        {},
        {**NO_MORE, "my_field": MORE, "taxonomy_topic": MORE},
    ),
]

# name, the decoded value of the parameter
FACETS_REFUSED = [
    ("p that is null", {"my_field": {"p": None}}),
    ("p that is a number", {"my_field": {"p": 5}}),
    ("c that is null", {"my_field": {"c": None}}),
    ("c that is a list", {"my_field": {"c": ["a"]}}),
    ("field value that is null", {"my_field": None}),
    ("field value that is a list", {"my_field": ["a"]}),
    ("field value that is a string", {"my_field": "a"}),
    ("field value that is a number", {"my_field": 5}),
    (
        "a valid field and one whose value is null",
        {"Subject": {"c": {"a": True}}, "my_field": None},
    ),
]

# The accepted values with fields of the schema, for the service level
FACETS_OF_THE_SCHEMA = [
    {"Subject": {"c": {"a": True, "b": True}}},
    {"Subject": {"c": {"a": False}}},
    {"Subject": {"m": True}},
    {"Subject": {"p": "ab"}},
    {"Subject": {"c": {"a": True}, "p": "ab", "m": True}},
    {"Subject": {}},
    {"Subject": {"c": {}, "m": True}},
    {
        "Subject": {"c": {"a": True}, "m": True},
        "portal_type": {"c": {"Document": True, "News Item": True}, "m": False},
    },
]


def names(table) -> list[str]:
    return [row[0] for row in table]


class TestNoConditions:
    """Table 1: the ways to say "no conditions"."""

    @pytest.mark.parametrize(
        "raw,expected",
        [(row[1], row[2]) for row in NO_CONDITIONS],
        ids=names(NO_CONDITIONS),
    )
    def test_extra_conditions(self, raw, expected):
        if expected == REFUSED:
            with pytest.raises(BadRequest):
                extra_filters(raw)
        else:
            assert extra_filters(raw) == []

    @pytest.mark.parametrize(
        "raw,expected",
        [(row[1], row[3]) for row in NO_CONDITIONS],
        ids=names(NO_CONDITIONS),
    )
    def test_facet_conditions(self, raw, expected):
        if expected == REFUSED:
            with pytest.raises(BadRequest):
                facet_filters(raw)
        else:
            conditions = FacetConditions.from_encoded(raw)
            assert conditions.field_conditions_solr == []
            assert conditions.contains_query == {}
            assert conditions.solr == ""

    @pytest.mark.parametrize(
        "raw",
        [row[1] for row in NO_CONDITIONS if row[0] in IGNORED_WITH_WARNING],
        ids=IGNORED_WITH_WARNING,
    )
    @pytest.mark.parametrize("read", [extra_filters, facet_filters])
    def test_value_that_cannot_be_decoded_is_ignored_with_a_warning(
        self, caplog, read, raw
    ):
        with caplog.at_level(logging.WARNING, logger="kitconcept.solr"):
            assert read(raw) == []
        assert "Ignoring invalid base64 encoded string" in caplog.text

    @pytest.mark.parametrize(
        "read,raw,warning",
        [
            (extra_filters, None, False),
            (extra_filters, "", False),
            (facet_filters, None, False),
            # the empty facet_conditions parameter is decoded, and fails
            (facet_filters, "", True),
        ],
        ids=["extra: absent", "extra: empty", "facet: absent", "facet: empty"],
    )
    def test_absent_or_empty_parameter_and_the_log(self, caplog, read, raw, warning):
        with caplog.at_level(logging.WARNING, logger="kitconcept.solr"):
            assert read(raw) == []
        assert bool(caplog.records) is warning


class TestFieldNames:
    """Table 2: the field names, the same for both parameters."""

    @pytest.mark.parametrize("name", FIELD_NAMES_ACCEPTED)
    def test_accepted(self, name):
        assert extra_filters(encoded(row_for_field(name))) == [f'{name}:("a")']
        assert facet_filters(encoded(facet_for_field(name))) == [
            f'{{!tag=cf_{name}}}({name}:"a")'
        ]

    @pytest.mark.parametrize("name", FIELD_NAMES_REFUSED)
    def test_refused(self, name):
        with pytest.raises(BadRequest):
            extra_filters(encoded(row_for_field(name)))
        with pytest.raises(BadRequest):
            facet_filters(encoded(facet_for_field(name)))

    @pytest.mark.parametrize("name", FIELD_NAMES_NOT_A_STRING)
    def test_not_a_string(self, name):
        with pytest.raises(BadRequest):
            extra_filters(encoded(row_for_field(name)))

    @pytest.mark.parametrize("name", FIELD_NAMES_REFUSED)
    def test_one_refused_name_refuses_all(self, name):
        with pytest.raises(BadRequest):
            extra_filters(encoded(row_for_field("Subject") + row_for_field(name)))
        with pytest.raises(BadRequest):
            facet_filters(
                encoded({**facet_for_field("Subject"), **facet_for_field(name)})
            )

    @pytest.mark.parametrize("name", FIELD_NAMES_REFUSED)
    def test_refused_as_the_field_of_a_date_range(self, name):
        with pytest.raises(BadRequest):
            extra_filters(encoded(row_for_bound("NOW", field=name)))


class TestExtraConditionRows:
    """Table 3: the rows of extra_conditions."""

    @pytest.mark.parametrize(
        "rows,expected",
        [row[1:] for row in ROWS_ACCEPTED],
        ids=names(ROWS_ACCEPTED),
    )
    def test_accepted(self, rows, expected):
        assert extra_filters(encoded(rows)) == expected

    @pytest.mark.parametrize(
        "rows", [row[1] for row in ROWS_REFUSED], ids=names(ROWS_REFUSED)
    )
    def test_refused(self, rows):
        with pytest.raises(BadRequest):
            extra_filters(encoded(rows))

    @pytest.mark.parametrize(
        "rows", [row[1] for row in ROWS_REFUSED], ids=names(ROWS_REFUSED)
    )
    def test_one_refused_row_refuses_all(self, rows):
        with pytest.raises(BadRequest):
            extra_filters(encoded(row_for_field("Subject") + rows))

    @pytest.mark.parametrize(
        "rows",
        [row[1] for row in ROWS_ACCEPTED + ROWS_REFUSED],
        ids=names(ROWS_ACCEPTED + ROWS_REFUSED),
    )
    def test_rows_are_no_facet_conditions(self, rows):
        """facet_conditions is an object, not a list."""
        with pytest.raises(BadRequest):
            facet_filters(encoded(rows))


class TestRangeBounds:
    """Table 4: the bounds of a range."""

    @pytest.mark.parametrize("bound", DATE_BOUNDS_ACCEPTED + NUMBER_BOUNDS_ACCEPTED)
    def test_accepted(self, bound):
        assert extra_filters(encoded(row_for_bound(bound))) == [
            f"effective:[{bound} TO *]"
        ]

    @pytest.mark.parametrize("bound", DATE_BOUNDS_ACCEPTED + NUMBER_BOUNDS_ACCEPTED)
    @pytest.mark.parametrize(
        "key,expected",
        [
            ("ge", "path_depth:[{} TO *]"),
            ("gr", "path_depth:{{{} TO *]"),
            ("le", "path_depth:[* TO {}]"),
            ("ls", "path_depth:[* TO {}}}"),
        ],
    )
    def test_accepted_as_any_bound(self, bound, key, expected):
        rows = [["path_depth", "date-range", {key: bound}]]
        assert extra_filters(encoded(rows)) == [expected.format(bound)]

    @pytest.mark.parametrize("bound", BOUNDS_REFUSED + BOUNDS_NOT_A_STRING)
    @pytest.mark.parametrize("key", ["ge", "gr", "le", "ls"])
    def test_refused(self, bound, key):
        rows = [["effective", "date-range", {key: bound}]]
        with pytest.raises(BadRequest):
            extra_filters(encoded(rows))

    @pytest.mark.parametrize("bound", BOUNDS_REFUSED + BOUNDS_NOT_A_STRING)
    def test_one_refused_bound_refuses_the_range(self, bound):
        rows = [["effective", "date-range", {"ge": "NOW", "le": bound}]]
        with pytest.raises(BadRequest):
            extra_filters(encoded(rows))


class TestFacetConditionValues:
    """Table 5: the values of facet_conditions for a field."""

    @pytest.mark.parametrize(
        "value,filters,contains,limits",
        [row[1:] for row in FACETS_ACCEPTED],
        ids=names(FACETS_ACCEPTED),
    )
    def test_accepted(self, value, filters, contains, limits):
        conditions = FacetConditions.from_encoded(encoded(value))
        assert conditions.field_conditions_solr == filters
        assert conditions.contains_query == contains
        # what the service returns, and what it asks Solr for
        assert conditions.more_dict(FACET_FIELD_DEFINITIONS, multiplier=1) == limits
        assert conditions.more_query(FACET_FIELD_DEFINITIONS, multiplier=2) == {
            f"f.{name}.facet.limit": 2 * limit for name, limit in limits.items()
        }

    def test_limits(self):
        assert FacetConditions.limit_less + 1 == LESS
        assert FacetConditions.limit_more == MORE

    @pytest.mark.parametrize(
        "value", [row[1] for row in FACETS_REFUSED], ids=names(FACETS_REFUSED)
    )
    def test_refused(self, value):
        with pytest.raises(BadRequest):
            FacetConditions.from_encoded(encoded(value))

    @pytest.mark.parametrize(
        "value",
        [row[1] for row in FACETS_ACCEPTED + FACETS_REFUSED],
        ids=names(FACETS_ACCEPTED + FACETS_REFUSED),
    )
    def test_facet_conditions_are_no_extra_conditions(self, value):
        """extra_conditions is a list, not an object."""
        with pytest.raises(BadRequest):
            extra_filters(encoded(value))


# --- The service -----------------------------------------------------------

EXTRA = "extra_conditions"
FACET = "facet_conditions"


def service_cases() -> list:
    """The subset for the service: parameter, raw value, status."""
    cases = []

    def add(table: str, name: str, param: str, raw: str | None, status: int):
        cases.append(pytest.param(param, raw, status, id=f"{table}: {name}: {param}"))

    def status_of(expected: str) -> int:
        return 400 if expected == REFUSED else 200

    # Table 1, every row, for both parameters
    for name, raw, extra, facet in NO_CONDITIONS:
        add("no conditions", name, EXTRA, raw, status_of(extra))
        add("no conditions", name, FACET, raw, status_of(facet))
    # Table 2
    for name in SCHEMA_FIELD_NAMES:
        add("field name", name, EXTRA, encoded(row_for_field(name)), 200)
        add("field name", name, FACET, encoded(facet_for_field(name)), 200)
    for name in FIELD_NAMES_REFUSED:
        add("field name", repr(name), EXTRA, encoded(row_for_field(name)), 400)
        add("field name", repr(name), FACET, encoded(facet_for_field(name)), 400)
    for name in FIELD_NAMES_NOT_A_STRING:
        add("field name", repr(name), EXTRA, encoded(row_for_field(name)), 400)
    # Table 3
    for name, rows, _ in ROWS_ACCEPTED:
        add("row", name, EXTRA, encoded(rows), 200)
    for name, rows in ROWS_REFUSED:
        add("row", name, EXTRA, encoded(rows), 400)
    add("row", "rows as facet conditions", FACET, encoded(ROWS_ACCEPTED[0][1]), 400)
    # Table 4: dates as the bounds of a date field, numbers as the
    # bounds of a field of whole numbers
    for bound in DATE_BOUNDS_ACCEPTED:
        add("bound", bound, EXTRA, encoded(row_for_bound(bound)), 200)
    for bound in WHOLE_NUMBER_BOUNDS:
        rows = row_for_bound(bound, field="path_depth")
        add("bound", bound, EXTRA, encoded(rows), 200)
    for bound in BOUNDS_REFUSED + BOUNDS_NOT_A_STRING:
        add("bound", repr(bound), EXTRA, encoded(row_for_bound(bound)), 400)
    # Table 5
    for value in FACETS_OF_THE_SCHEMA:
        add("facet", json.dumps(value), FACET, encoded(value), 200)
    for name, value in FACETS_REFUSED:
        add("facet", name, FACET, encoded(value), 400)
    add(
        "facet",
        "facets as extra conditions",
        EXTRA,
        encoded(FACETS_ACCEPTED[0][1]),
        400,
    )
    return cases


class TestService:
    """The @solr service answers with a 200 or with a 400."""

    @pytest.mark.parametrize("param,raw,status", service_cases())
    def test_status(self, get_response, param, raw, status):
        params = {"q": ""}
        if raw is not None:
            params[param] = raw
        response = get_response("/@solr", params)
        assert response.status_code == status
        data = response.json()
        if status == 200:
            assert "response" in data
        else:
            assert data["type"] == "BadRequest"
            # refused by the service, not by Solr
            assert not data["message"].startswith("Solr rejected the query")

    def test_no_conditions_find_everything_visible(self, get_response):
        """Each way to say "no conditions" gives the same answer."""
        expected = get_response("/@solr", {"q": ""}).json()["response"]["numFound"]
        assert expected > 0
        for name, raw, extra, facet in NO_CONDITIONS:
            for param, answer in ((EXTRA, extra), (FACET, facet)):
                if raw is None or answer == REFUSED:
                    continue
                response = get_response("/@solr", {"q": "", param: raw})
                assert response.json()["response"]["numFound"] == expected, name


# --- The sort parameter ----------------------------------------------------
#
# A comma separated list of clauses "<field> <direction>". The field is
# `score` or a field name, with the rules of the field name of a
# condition. Solr would also read a function as a clause: the service
# does not pass one on. Every other form that Solr reads is accepted,
# and is passed on in one form.

# the value of the parameter, and what is sent to Solr
SORT_ACCEPTED = [
    ("", ""),
    ("sortable_title asc", "sortable_title asc"),
    ("sortable_title desc", "sortable_title desc"),
    ("effective desc", "effective desc"),
    ("score desc", "score desc"),
    ("score asc", "score asc"),
    ("my_field asc", "my_field asc"),
    ("my.field-x desc", "my.field-x desc"),
    ("_field asc", "_field asc"),
    ("1field asc", "1field asc"),
    ("Straße asc", "Straße asc"),
    # several clauses, and the whitespace around the comma
    ("sortable_title asc,effective desc", "sortable_title asc,effective desc"),
    ("sortable_title asc, effective desc", "sortable_title asc,effective desc"),
    ("sortable_title asc ,effective desc", "sortable_title asc,effective desc"),
    ("sortable_title asc , effective desc", "sortable_title asc,effective desc"),
    (
        "portal_type asc,sortable_title asc,effective desc",
        "portal_type asc,sortable_title asc,effective desc",
    ),
    ("score desc, score asc", "score desc,score asc"),
    # the whitespace between the field and the direction, and around
    ("effective  desc", "effective desc"),
    ("effective\tdesc", "effective desc"),
    ("effective\ndesc", "effective desc"),
    ("effective\rdesc", "effective desc"),
    ("effective\u3000desc", "effective desc"),
    (" sortable_title asc", "sortable_title asc"),
    ("sortable_title asc ", "sortable_title asc"),
    ("  sortable_title   desc  ", "sortable_title desc"),
    ("sortable_title asc\n", "sortable_title asc"),
    (
        "sortable_title \t\n asc \n,\t effective \t desc \n",
        "sortable_title asc,effective desc",
    ),
    # the direction in any letter case
    ("sortable_title ASC", "sortable_title asc"),
    ("sortable_title Asc", "sortable_title asc"),
    ("sortable_title DESC", "sortable_title desc"),
    ("sortable_title DeSc", "sortable_title desc"),
    ("effective DESC,sortable_title ASC", "effective desc,sortable_title asc"),
    # the older names of the directions
    ("sortable_title top", "sortable_title desc"),
    ("sortable_title bottom", "sortable_title asc"),
    ("sortable_title TOP", "sortable_title desc"),
    ("effective top,sortable_title Bottom", "effective desc,sortable_title asc"),
    # a comma at the very end
    ("sortable_title asc,", "sortable_title asc"),
    ("sortable_title asc ,", "sortable_title asc"),
    ("sortable_title asc,effective desc,", "sortable_title asc,effective desc"),
]

SORT_REFUSED = [
    # no clause
    " ",
    ",",
    "asc",
    "desc",
    " asc",
    " desc",
    # no direction, or another word for it
    "effective",
    "sortable_title",
    "score",
    "effective descending",
    "effective reverse",
    "effective up",
    "-sortable_title",
    "+sortable_title",
    "sortable_title:asc",
    "sortable_title=asc",
    # more than a field and a direction
    "sortable title asc",
    "sortable_title asc desc",
    "sortable_title asc nulls last",
    "sortable_title asc effective desc",
    # an empty clause
    ",sortable_title asc",
    "sortable_title asc,,effective desc",
    "sortable_title asc,,",
    "sortable_title asc, ",
    "sortable_title asc,\n",
    "sortable_title,effective desc",
    "sortable_title asc;effective desc",
    # a space that Solr does not read as whitespace
    "sortable_title\u00a0asc",
    "sortable_title asc\u00a0",
    "sortable_title\u0085asc",
    "sortable_title\x00asc",
    # functions
    "sum(1,2) desc",
    "sum(path_depth,1) desc",
    "div(1,path_depth) asc",
    "field(path_depth) desc",
    "field(sortable_title) asc",
    "top(sortable_title) asc",
    "ms(NOW,effective) asc",
    "if(exists(path_depth),1,0) desc",
    "score() desc",
    # functions with a query of their own
    "query($qq) desc",
    "query({!v='Subject:a'}) desc",
    "exists(query({!v='Subject:a'})) desc",
    # local parameters
    "{!func}path_depth desc",
    "{!func}sum(1,2) desc",
    "{!v=score} desc",
    "$score desc",
    # the field names that a condition does not accept either
    "_val_ desc",
    '_val_:"sum(1,2)" desc',
    "_query_ desc",
    "allowedRolesAndUsers asc",
    "allowedRolesAndUsers desc,sortable_title asc",
    "AND asc",
    "OR desc",
    "NOT asc",
    "sortable_title:x asc",
    'sortable_title" asc',
    '"sortable_title" asc',
    "'sortable_title' asc",
    "[sortable_title asc]",
    ".field asc",
    "-field asc",
    "*",
    "* asc",
    # encoded twice
    "sortable_title%20asc",
    "sortable_title+asc",
]

SORT_NOT_A_STRING = [5, None, True, ["sortable_title asc"], {"sortable_title": "asc"}]

# Accepted by the service, rejected by Solr: no such field in the
# schema, a field that cannot be sorted on, and `score` in another
# spelling (a field name like any other, which the schema does not
# have).
SORT_REJECTED_BY_SOLR = [
    "nosuchfield asc",
    "my.field-x asc",
    "null asc",
    "undefined asc",
    "relevance asc",
    "SearchableText asc",
    "Score desc",
    "SCORE desc",
]

# For the service: sorts with a known order of the three documents that
# a search for "public" finds, and forms that give the same order
SORT_ORDERS = [
    (
        "sortable_title asc",
        ["public-folder", "public-link", "public-page"],
        [
            "sortable_title ASC",
            "sortable_title bottom",
            " sortable_title\tasc\n",
            "sortable_title asc,",
            "sortable_title asc,effective desc",
            "sortable_title asc , effective  DESC ,",
        ],
    ),
    (
        "sortable_title desc",
        ["public-page", "public-link", "public-folder"],
        [
            "sortable_title DESC",
            "sortable_title DeSc",
            "sortable_title top",
            "sortable_title TOP",
            "  sortable_title   desc  ",
            "sortable_title desc, score desc",
        ],
    ),
    (
        "path_string asc",
        ["public-folder", "public-link", "public-page"],
        ["path_string Asc", "path_string bottom,sortable_title desc"],
    ),
    (
        "score desc,sortable_title desc",
        None,
        ["score top, sortable_title DESC", "score DESC ,sortable_title top,"],
    ),
    ("score asc,sortable_title asc", None, ["score bottom,sortable_title ASC"]),
    ("effective desc,sortable_title asc", None, ["effective top , sortable_title asc"]),
]


class TestSort:
    """The sort parameter: what is accepted, and what is sent to Solr."""

    @pytest.mark.parametrize("value,expected", SORT_ACCEPTED)
    def test_accepted(self, value, expected):
        assert validate_sort(value) == expected

    @pytest.mark.parametrize("value", [row[1] for row in SORT_ACCEPTED])
    def test_what_is_sent_is_accepted_as_it_is(self, value):
        assert validate_sort(value) == value

    @pytest.mark.parametrize("value", SORT_REFUSED + SORT_NOT_A_STRING)
    def test_refused(self, value):
        with pytest.raises(BadRequest) as excinfo:
            validate_sort(value)
        # one message, without the value
        assert str(excinfo.value) == (
            "Invalid 'sort': needs a comma separated list of '<field> asc' or "
            "'<field> desc', where <field> is a field name or 'score'"
        )

    @pytest.mark.parametrize(
        "value", [value for value in SORT_REFUSED if value.strip() not in ("", ",")]
    )
    def test_one_refused_clause_refuses_all(self, value):
        for combined in (f"sortable_title asc,{value}", f"{value},sortable_title asc"):
            with pytest.raises(BadRequest):
                validate_sort(combined)

    @pytest.mark.parametrize(
        "name",
        # a space around the name is only whitespace in a sort clause
        [name for name in FIELD_NAMES_REFUSED if name == name.strip()],
    )
    def test_field_names_refused_as_in_a_condition(self, name):
        with pytest.raises(BadRequest):
            validate_sort(f"{name} asc")

    @pytest.mark.parametrize("name", FIELD_NAMES_ACCEPTED)
    def test_field_names_accepted_as_in_a_condition(self, name):
        assert validate_sort(f"{name} desc") == f"{name} desc"

    @pytest.mark.parametrize("value", SORT_REJECTED_BY_SOLR)
    def test_left_to_solr(self, value):
        assert validate_sort(value) == value


@pytest.fixture
def sorts_sent_to_solr():
    """Record the queries that are sent to Solr."""
    sent = []
    search = SolrConnection.search

    def recording(self, **params):
        sent.append(params)
        return search(self, **params)

    with mock.patch.object(SolrConnection, "search", recording):
        yield sent


class TestSortService:
    """The sort parameter of the @solr service."""

    @staticmethod
    def order(response) -> list[str]:
        assert response.status_code == 200, response.text
        docs = response.json()["response"]["docs"]
        return [doc["path_string"].rsplit("/", 1)[-1] for doc in docs]

    def test_no_sort_is_the_order_of_the_score(self, get_response, sorts_sent_to_solr):
        expected = self.order(get_response("/@solr", {"q": "public"}))
        assert len(expected) == 3
        assert "sort" not in sorts_sent_to_solr[0]
        assert self.order(get_response("/@solr", {"q": "public", "sort": ""})) == (
            expected
        )
        assert sorts_sent_to_solr[1]["sort"] == ""
        assert (
            self.order(get_response("/@solr", {"q": "public", "sort": "score desc"}))
            == expected
        )

    @pytest.mark.parametrize("sort,expected,same", SORT_ORDERS)
    def test_order(self, get_response, sorts_sent_to_solr, sort, expected, same):
        order = self.order(get_response("/@solr", {"q": "public", "sort": sort}))
        assert sorted(order) == ["public-folder", "public-link", "public-page"]
        if expected is not None:
            assert order == expected
        assert sorts_sent_to_solr[-1]["sort"] == sort
        for other in same:
            response = get_response("/@solr", {"q": "public", "sort": other})
            assert self.order(response) == order, other

    @pytest.mark.parametrize("value,expected", SORT_ACCEPTED)
    def test_accepted_is_sent_in_one_form(
        self, get_response, sorts_sent_to_solr, value, expected
    ):
        response = get_response("/@solr", {"q": "", "sort": value})
        # a field of the schema, or Solr rejects the query
        assert response.status_code in (200, 400)
        assert [params["sort"] for params in sorts_sent_to_solr] == [expected]

    @pytest.mark.parametrize("value", SORT_REFUSED)
    def test_refused_without_a_request_to_solr(
        self, get_response, sorts_sent_to_solr, value
    ):
        response = get_response("/@solr", {"q": "", "sort": value})
        assert response.status_code == 400
        data = response.json()
        assert data["type"] == "BadRequest"
        assert data["message"].startswith("Invalid 'sort'")
        assert sorts_sent_to_solr == []

    @pytest.mark.parametrize("value", SORT_REJECTED_BY_SOLR)
    def test_rejected_by_solr(self, get_response, sorts_sent_to_solr, value):
        response = get_response("/@solr", {"q": "", "sort": value})
        assert response.status_code == 400
        assert response.json()["message"].startswith("Solr rejected the query")
        assert len(sorts_sent_to_solr) == 1

    def test_repeated_parameter(self, get_response, sorts_sent_to_solr):
        """Solr reads the first one only: so does the service."""
        params = {"q": "public", "sort:list": ["sortable_title desc", "x"]}
        assert self.order(get_response("/@solr", params)) == [
            "public-page",
            "public-link",
            "public-folder",
        ]
        assert sorts_sent_to_solr[0]["sort"] == "sortable_title desc"
        params = {"q": "", "sort:list": ["sum(1,2) desc", "sortable_title asc"]}
        assert get_response("/@solr", params).status_code == 400
        assert len(sorts_sent_to_solr) == 1

    @pytest.mark.parametrize(
        "path,params",
        [
            ("/@solr-suggest", {"query": "public"}),
            ("/@rag-search", {"q": "How much vacation do I get?"}),
        ],
    )
    @pytest.mark.parametrize("value", ["sum(1,2) desc", "sortable_title desc"])
    def test_other_services_have_no_sort(self, get_response, path, params, value):
        """The parameter is not read: the answer is the same with it."""
        expected = get_response(path, params)
        response = get_response(path, {**params, "sort": value})
        assert response.status_code == expected.status_code == 200
        assert response.json() == expected.json()
