"""Request input that is written into a Solr query.

A value that is quoted (``quoted``, or ``escape`` between quotes) cannot
leave its quotes. A field name and a range bound cannot be quoted, so
they are restricted to the characters such a token is made of. Anything
else is a ``BadRequest`` (400): never dropped silently, never passed on.
"""

from collective.solr.exceptions import SolrConnectionException
from contextlib import contextmanager
from zExceptions import BadRequest

import re


# A Solr field name. Solr recommends letters, digits and underscores,
# not starting with a digit, but does not enforce it, and the field
# names of a custom frontend are not known here: so a name may be any
# word character (letters of any script, digits, the underscore), and
# also a dot or a hyphen after the first character. That leaves out
# whitespace and every character of the query syntax.
re_field_name = re.compile(r"\w[\w.\-]*")

# The operators of the query syntax: Solr does not read them as a field
# name.
RESERVED_WORDS = frozenset({"AND", "OR", "NOT"})

# The magic field names of the Solr query parser: they are no fields,
# their value is parsed as a query of its own (SolrQueryParserBase,
# MagicFieldName: exactly these two, looked up as they are spelled).
MAGIC_FIELD_NAMES = frozenset({"_query_", "_val_"})

# Fields that a request may not filter on. allowedRolesAndUsers holds
# the roles, users and groups that may see a document: a filter on it
# would tell who else has access to the documents that the user sees.
FORBIDDEN_FIELD_NAMES = frozenset({"allowedRolesAndUsers"})

# A bound of a range: a date ("2021-02-01T00:00:00.123Z") or NOW, each
# with optional date math ("NOW/DAY-7DAYS"), a number, or "*" for an
# open end.
_DATE = r"-?\d{4,}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z"
_UNIT = r"(YEAR|MONTH|DAY|HOUR|MINUTE|SECOND|MILLISECOND|MILLI)S?|DATE"
_MATH = rf"([+-]\d+({_UNIT})|/({_UNIT}))*"
_NUMBER = r"-?\d+(\.\d+)?"
re_range_bound = re.compile(rf"\*|(NOW|{_DATE}){_MATH}|{_NUMBER}")


# The directions of a sort clause, as Solr reads them (in any letter
# case; "top" and "bottom" are its older names for them), and the form
# in which they are passed on.
SORT_DIRECTIONS = {"asc": "asc", "bottom": "asc", "desc": "desc", "top": "desc"}

# What Solr reads as whitespace in the sort parameter (the whitespace
# of Java, which leaves out the no-break spaces and the next line
# character).
re_sort_whitespace = re.compile(r"[^\S\x85\xa0\u2007\u202f]+")

SORT_MESSAGE = (
    "Invalid 'sort': needs a comma separated list of '<field> asc' or "
    "'<field> desc', where <field> is a field name or 'score'"
)


def validate_field_name(field_name, param: str) -> str:
    """Return the field name, or raise BadRequest if it is not one."""
    if not isinstance(field_name, str) or not re_field_name.fullmatch(field_name):
        raise BadRequest(
            f"Invalid field name in '{param}' [{field_name!r}]: a field name "
            "may only contain letters, digits, underscores, and, after the "
            "first character, dots and hyphens"
        )
    if field_name in RESERVED_WORDS or field_name in MAGIC_FIELD_NAMES:
        raise BadRequest(
            f"Invalid field name in '{param}' [{field_name!r}]: a reserved word"
        )
    if field_name in FORBIDDEN_FIELD_NAMES:
        raise BadRequest(
            f"Invalid field name in '{param}' [{field_name!r}]: this field "
            "cannot be used in a condition"
        )
    return field_name


def validate_range_bound(value, param: str) -> str:
    """Return the bound of a range, or raise BadRequest if it is not one."""
    if not isinstance(value, str) or not re_range_bound.fullmatch(value):
        raise BadRequest(
            f"Invalid range bound in '{param}' [{value!r}]: expected a date, "
            "a date math expression, a number or *"
        )
    return value


def validate_sort(value) -> str:
    """Return the sort parameter for Solr, or raise BadRequest.

    Solr also reads a function as a sort clause, and a function can
    hold a query of its own: the order of the results could then
    depend on documents that the user may not see, and a function can
    be expensive. So a clause is a field name, or `score`, and a
    direction, and nothing else. The field name follows the rules of
    the field name of a condition.

    Every other form that Solr reads is accepted: the directions in
    any letter case and by their older names, any whitespace between
    the parts, a comma at the very end. The value is passed on in one
    form (`<field> <direction>,<field> <direction>`), which gives the
    same order.

    An empty value is no sort, as an absent one.
    """
    if value == "":
        return value
    if not isinstance(value, str):
        raise BadRequest(SORT_MESSAGE)
    clauses = []
    for clause in value.removesuffix(",").split(","):
        parts = [part for part in re_sort_whitespace.split(clause) if part]
        if len(parts) != 2:
            raise BadRequest(SORT_MESSAGE)
        field_name, direction = parts
        try:
            validate_field_name(field_name, "sort")
        except BadRequest:
            raise BadRequest(SORT_MESSAGE) from None
        if direction.lower() not in SORT_DIRECTIONS:
            raise BadRequest(SORT_MESSAGE)
        clauses.append(f"{field_name} {SORT_DIRECTIONS[direction.lower()]}")
    return ",".join(clauses)


def quoted(value: str) -> str:
    """Return the value as a quoted term that it cannot leave.

    Between quotes only the quote and the backslash have a meaning, so
    only these are escaped: every other character is kept as it is.
    """
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


@contextmanager
def solr_bad_request():
    """Turn a query that Solr rejects into a BadRequest.

    Input that passes the checks above can still be wrong for the
    schema: a field that does not exist, a date range on a field that
    holds no dates, date math that leaves the range of dates. Solr
    answers such a query with a 400, and so does the service. The
    message of Solr is not passed on.
    """
    try:
        yield
    except SolrConnectionException as exc:
        if str(exc.httpcode) == "400":
            raise BadRequest(
                "Solr rejected the query: a field name, a value or a parameter "
                "of the request does not fit the Solr schema"
            ) from exc
        raise
