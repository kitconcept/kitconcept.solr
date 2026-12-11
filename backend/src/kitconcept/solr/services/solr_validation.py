"""Request input that is written into a Solr query.

A value that is quoted (``quoted``, or ``escape`` between quotes) cannot
leave its quotes. A field name and a range bound cannot be quoted, so
they are restricted to the characters such a token is made of. Anything
else is a ``BadRequest`` (400): never dropped silently, never passed on.
"""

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


def quoted(value: str) -> str:
    """Return the value as a quoted term that it cannot leave.

    Between quotes only the quote and the backslash have a meaning, so
    only these are escaped: every other character is kept as it is.
    """
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
