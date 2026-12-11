from kitconcept.solr.services.solr_utils import escape
from kitconcept.solr.services.solr_utils import replace_reserved
from kitconcept.solr.services.solr_validation import validate_field_name
from kitconcept.solr.services.solr_validation import validate_range_bound
from zExceptions import BadRequest

import base64
import binascii
import json
import logging


logger = logging.getLogger("kitconcept.solr")
logger.setLevel(logging.DEBUG)


PARAM = "extra_conditions"


def escape_fieldname(fieldname):
    # A field name cannot be quoted or escaped: it is checked instead.
    return validate_field_name(fieldname, PARAM)


def range_bound(value):
    return validate_range_bound(value, PARAM)


def escape_value(value):
    return '"' + (escape(value)) + '"'


class SolrExtraConditions:
    config: object

    def __init__(self, config: dict):
        self.config = config

    @classmethod
    def from_encoded(cls, raw: str):
        # An empty string (e.g. a bare extra_conditions= URL
        # parameter from the results page) means no conditions, like an
        # absent parameter - not invalid input worth a log warning.
        if raw:
            try:
                config = json.loads(base64.b64decode(raw))
            except (
                UnicodeDecodeError,
                json.decoder.JSONDecodeError,
                binascii.Error,
            ):
                logger.warning("Ignoring invalid base64 encoded string", exc_info=True)
                config = []
        else:
            config = []
        return cls(config)

    def query_list(self):
        results = []
        if not isinstance(self.config, list):
            raise BadRequest(
                f"Invalid extra conditions [{self.config!r}], needs a list of "
                "[fieldname, kind, condition] rows"
            )
        for row in self.config:
            try:
                [fieldname, kind, condition] = row
            except (TypeError, ValueError) as err:
                raise BadRequest(
                    f"Invalid extra condition row [{row}], needs: [fieldname, kind, condition]"  # noqa: E501
                ) from err
            fieldname = escape_fieldname(fieldname)
            if kind not in ("date-range", "string"):
                raise BadRequest(f"Wrong condition type [{kind!r}]")
            if not isinstance(condition, dict):
                raise BadRequest(
                    f"Invalid options for condition '{kind}', needs an object "
                    f"[{condition!r}]"
                )
            if kind == "date-range":
                keys = set(condition.keys())
                if (
                    not keys.issubset({"ge", "le", "gr", "ls"})
                    or {"ge", "gr"}.issubset(keys)
                    or {"le", "ls"}.issubset(keys)
                ):
                    raise BadRequest(
                        f"invalid keys in options for condition 'date-range' [{keys}]"
                    )
                result = f"{fieldname}:"
                if "ge" in condition:
                    value = range_bound(condition["ge"])
                    result += f"[{value} TO "
                elif "gr" in condition:
                    value = range_bound(condition["gr"])
                    result += f"{{{value} TO "
                else:
                    result += "[* TO "
                if "le" in condition:
                    value = range_bound(condition["le"])
                    result += f"{value}]"
                elif "ls" in condition:
                    value = range_bound(condition["ls"])
                    result += f"{value}}}"
                else:
                    result += "*]"
            elif kind == "string":
                keys = set(condition.keys())
                if not keys.issubset({"in"}):
                    raise BadRequest(
                        "invalid keys in options for condition 'string', "
                        f"supported: 'in' [{keys}]"
                    )
                if "in" not in condition:
                    raise BadRequest("missing 'in' in options for condition 'string'")
                else:
                    if type(condition["in"]) is not list:
                        raise BadRequest(
                            "invalid type for condition 'string' "
                            f"[{type(condition['in'])}]"
                        )
                    if not all(isinstance(term, str) for term in condition["in"]):
                        raise BadRequest(
                            "invalid term for condition 'string', needs strings "
                            f"[{condition['in']!r}]"
                        )
                    if len(condition["in"]) == 0:
                        # Empty list, ignore
                        continue
                    # Terms are exact values (e.g. a portal_type like
                    # "News Item"): quote them, otherwise a space would
                    # split the term and leak half of it out of the
                    # field query. escape() keeps a quote inside a term
                    # from breaking out of the quoting.
                    result = f"{fieldname}:"
                    result += (
                        "("
                        + " OR ".join([
                            f'"{escape(replace_reserved(term))}"'
                            for term in condition["in"]
                        ])
                        + ")"
                    )
            results.append(result)
        return results
