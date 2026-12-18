"""The permission field cannot be used in a condition of a request.

Without this, a user could ask which of the documents they see are
visible for a given role, user or group, and so learn who else has
access to them, and which user and group names exist.
"""

import base64
import json
import pytest


def encoded(o) -> str:
    return base64.b64encode(json.dumps(o).encode("utf-8")).decode("ascii")


SERVICES = [
    ("/@solr", {"q": ""}),
    ("/@solr-suggest", {"query": "public"}),
    ("/@rag-search", {"q": "How much vacation do I get?"}),
]


class TestPermissionFieldIsNoCondition:
    @pytest.mark.parametrize("path,params", SERVICES)
    @pytest.mark.parametrize("principal", ["Anonymous", "Manager", "user$admin"])
    def test_extra_conditions(self, get_response, path, params, principal):
        conditions = encoded([["allowedRolesAndUsers", "string", {"in": [principal]}]])
        response = get_response(path, {**params, "extra_conditions": conditions})
        assert response.status_code == 400
        assert response.json()["type"] == "BadRequest"

    @pytest.mark.parametrize("principal", ["Anonymous", "Manager", "user$admin"])
    def test_facet_conditions(self, get_response, principal):
        conditions = encoded({"allowedRolesAndUsers": {"c": {principal: True}}})
        response = get_response("/@solr", {"q": "", "facet_conditions": conditions})
        assert response.status_code == 400
        assert response.json()["type"] == "BadRequest"
