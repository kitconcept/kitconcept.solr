from kitconcept.solr.services.solr_validation import validate_field_name
from plone import api
from zExceptions import BadRequest

import base64
import binascii
import json
import logging
import re


logger = logging.getLogger("kitconcept.solr")
logger.setLevel(logging.DEBUG)


SPECIAL_CHARS = [
    "+",
    "-",
    "&",
    "|",
    "!",
    "(",
    ")",
    "{",
    "}",
    "[",
    "]",
    "^",
    '"',
    "~",
    "*",
    "?",
    ":",
    "/",
]


def escape(term):
    # Backslash has to escape itself
    term = term.replace("\\", "\\\\")
    # Escape all chars in the list
    for char in SPECIAL_CHARS:
        term = term.replace(char, "\\" + char)
    return term


def replace_colon(term):
    return term.replace(":", "$")


re_replace_reserved = re.compile(r"\b(AND|OR|NOT)\b")


def replace_reserved(query):
    return re_replace_reserved.sub(lambda m: m.group(0).lower(), query)


def exact_values_condition(fieldname: str, values, param: str) -> str | None:
    """A filter query for a string field that holds any of the values.

    `values` is the raw request parameter `param`: one value, or a list
    of them (they are ORed, as the Plone catalog does for a keyword
    index). Returns None if there is nothing to filter by.

    Each value is one exact term (a keyword may hold spaces, quotes,
    colons...), so it is quoted. escape() keeps a quote or a backslash
    inside the value from breaking out of the quoting. The reserved
    words (AND, OR, NOT) are left alone: inside the quotes they are no
    operators, and lowercasing them would change the value.
    """
    if not values:
        return None
    if isinstance(values, str):
        values = [values]
    if not isinstance(values, list | tuple) or not all(
        isinstance(value, str) for value in values
    ):
        raise BadRequest(
            f"Property '{param}' must be a string or a list of strings, if specified"
        )
    terms = [f'"{escape(value)}"' for value in values if value]
    if not terms:
        return None
    return f"{fieldname}:({' OR '.join(terms)})"


class SolrConfigError(BadRequest):
    pass


class SolrConfig:
    config: dict
    filters: list

    def __init__(self):
        self.config = api.portal.get_registry_record("kitconcept.solr.config")
        search_tabs = self.config.get("searchTabs", [])
        self.filters = [item["filter"] for item in search_tabs]
        self.listOflayouts = [item.get("layouts", None) for item in search_tabs]
        self.listOfFacetFields = [item.get("facetFields", []) for item in search_tabs]

    @property
    def labels(self):
        labels = [item.get("label", "") for item in self.config.get("searchTabs", [])]
        if len(labels) == 0:
            raise SolrConfigError(
                "Error parsing solr config, searchTabs either missing or empty"
            )
        invalid_labels = [label for label in labels if not label]
        if invalid_labels:
            raise SolrConfigError(
                "Error parsing solr config, missing label in searchTabs. "
                "Labels are mandatory."
            )
        return labels

    def select_condition(self, group_select: int) -> str:
        filters = self.filters
        base_query = "{!tag=typefilter}"
        condition = filters[group_select]
        return f"{base_query}{condition}"

    @staticmethod
    def _field_name(item) -> str:
        """Extract the field name from a fieldList item (string or dict)."""
        if isinstance(item, dict):
            return item["name"]
        return item

    @property
    def field_list(self) -> str:
        raw_value = self.config.get("fieldList", [])
        names = [self._field_name(item) for item in raw_value]
        invalid_fields = [name for name in names if "," in name]
        if invalid_fields:
            raise SolrConfigError(
                "Error parsing solr config, fieldList item contains comma (,) "
                "which is prohibited"
            )
        return ",".join(names)

    @property
    def vocabularies(self) -> list:
        raw_value = self.config.get("fieldList", [])
        return [
            {"field": item["name"], **item["vocabulary"]}
            for item in raw_value
            if isinstance(item, dict) and "vocabulary" in item
        ]

    def select_layouts(self, group_select: int) -> list:
        return self.listOflayouts[group_select]

    def select_facet_fields(self, group_select: int) -> list:
        return self.listOfFacetFields[group_select]


# The keys of the value of a field in facet_conditions. On the wire they
# are single letters, to keep the encoded parameter small.
# MUST match the keys in the frontend:
# frontend/packages/volto-solr/src/components/theme/SolrSearch/facetConditionKeys.js
#
# The selected values of the facet: an object of value -> selected
FACET_KEY_SELECTED = "c"
# The text typed into the filter box of the facet: only the values that
# contain it are listed (facet.contains)
FACET_KEY_CONTAINS = "p"
# The "show more" flag: list more values of the facet
FACET_KEY_MORE = "m"


class FacetConditions:
    config: dict
    # The limits are hardcoded ATM and limit_less MUST match the on the client.
    limit_less: int = 5
    limit_more: int = 100

    def __init__(self, config: dict):
        self.config = self.validated(config)

    @staticmethod
    def validated(config) -> dict:
        """Return the config, or raise BadRequest if it is malformed.

        The keys are field names that are written into the filter
        queries, the exclusion tags and the names of the facet
        parameters: they have to be field names and nothing else.
        """
        param = "facet_conditions"
        if not isinstance(config, dict):
            raise BadRequest(
                f"Invalid '{param}' [{config!r}], needs an object keyed by field name"
            )
        for name, field in config.items():
            validate_field_name(name, param)
            if (
                not isinstance(field, dict)
                or not isinstance(field.get(FACET_KEY_SELECTED, {}), dict)
                or not isinstance(field.get(FACET_KEY_CONTAINS, ""), str)
            ):
                raise BadRequest(
                    f"Invalid '{param}' for the field '{name}' [{field!r}]"
                )
        return config

    @classmethod
    def from_encoded(cls, raw: str | None):
        if raw is not None:
            try:
                config = json.loads(base64.b64decode(raw))
            except (
                UnicodeDecodeError,
                json.decoder.JSONDecodeError,
                binascii.Error,
            ):
                logger.warning("Ignoring invalid base64 encoded string", exc_info=True)
                config = {}
        else:
            config = {}
        return cls(config)

    @staticmethod
    def value_condition(field_name: str, value: str, selected: bool):
        return (
            (f'{field_name}:"{escape(value)}"' if value else f'{field_name}:["" TO *]')
            if selected
            else None
        )

    @classmethod
    def value_conditions(cls, field_name, field):
        return (
            cls.value_condition(field_name, key, value)
            for key, value in field.get(FACET_KEY_SELECTED, {}).items()
            if cls.value_condition(field_name, key, value) is not None
        )

    @classmethod
    def field_condition(cls, field_name, field):
        conditions = list(cls.value_conditions(field_name, field))
        return " OR ".join(f"({item})" for item in conditions) if conditions else ""

    def field_conditions(self):
        return (
            self.field_condition(name, value)
            for name, value in self.config.items()
            if self.field_condition(name, value)
        )

    def field_conditions_with_name(self):
        return (
            (name, self.field_condition(name, value))
            for name, value in self.config.items()
            if self.field_condition(name, value)
        )

    @property
    def field_conditions_solr(self):
        return [
            f"{{!tag=cf_{name}}}{condition}"
            for name, condition in self.field_conditions_with_name()
        ]

    def ex_all_facets(self, extending=None):
        if extending is None:
            extending = []
        tag_names = extending + [
            f"cf_{name}"
            for name, condition in self.field_conditions_with_name()
            if condition
        ]
        joined_tag_names = ",".join(tag_names)
        return f"{{!ex={joined_tag_names}}}"

    def ex_field_facet(self, field_name):
        active_fields = [name for name, _ in self.field_conditions_with_name()]
        return f"{{!ex=cf_{field_name}}}" if field_name in active_fields else ""

    @property
    def solr(self):
        conditions = list(self.field_conditions())
        if not conditions:
            return ""

        if len(conditions) == 1:
            return conditions[0]

        return " AND ".join(f"({condition})" for condition in conditions)

    @property
    def contains_query(self):
        return {
            f"f.{name}.facet.contains": config.get(FACET_KEY_CONTAINS, "")
            for name, config in self.config.items()
            if config.get(FACET_KEY_CONTAINS, "")
        }

    def more_query(self, facet_fields, multiplier):
        return {
            f"f.{field['name']}.facet.limit": (
                multiplier * self.limit_more
                if self.config.get(field["name"], {}).get(FACET_KEY_MORE, False)
                else multiplier * (self.limit_less + 1)
            )
            for field in facet_fields
        }

    def more_dict(self, facet_fields, multiplier):
        return {
            field["name"]: (
                multiplier * self.limit_more
                if self.config.get(field["name"], {}).get(FACET_KEY_MORE, False)
                else multiplier * (self.limit_less + 1)
            )
            for field in facet_fields
        }


def fix_value(v):
    # XXX this should probably fix in the catalog
    return None if v == "None" else v


def get_facet_fields_result(raw_facet_fields_result, facet_fields, more_dict):
    result = []

    for field_def in facet_fields:
        name = field_def["name"]
        full_array = raw_facet_fields_result[name]
        limit = more_dict[name]

        # Pair values with counts, fixing the value
        paired = zip(
            map(fix_value, full_array[::2]),
            full_array[1::2],
            strict=False,
        )

        # Filter out nulls, empty strings, and reverse tokens
        filtered = [
            (value, count)
            for value, count in paired
            if count > 0 and value and not value.startswith("\x01")
        ]

        # Slice to the desired limit
        result.append((field_def, filtered[:limit]))

    return result
