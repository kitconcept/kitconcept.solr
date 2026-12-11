"""Module where all interfaces, events and exceptions live."""

from kitconcept.solr import _
from plone.schema import JSONField
from zope import schema
from zope.interface import Interface
from zope.publisher.interfaces.browser import IDefaultBrowserLayer

import json


class IKitconceptSolrLayer(IDefaultBrowserLayer):
    """Marker interface that defines a browser layer."""


CONFIG_SCHEMA = json.dumps({
    "type": "object",
    "properties": {
        "fieldList": {
            "type": "array",
            "items": {
                "oneOf": [
                    {"type": "string"},
                    {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "vocabulary": {
                                "type": "object",
                                "properties": {
                                    "name": {"type": "string"},
                                    "isMultilingual": {"type": "boolean"},
                                },
                                "required": ["name"],
                            },
                        },
                        "required": ["name"],
                    },
                ],
            },
        },
        "searchTabs": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "label": {"type": "string"},
                    "filter": {"type": "string"},
                },
            },
        },
    },
})

DEFAULT_CONFIG = {
    "fieldList": [
        "UID",
        "Title",
        "Description",
        "Type",
        "effective",
        "start",
        "created",
        "end",
        "path_string",
        "mime_type",
        "phone",
        "email",
        "location",
        "image_scales",
        "image_field",
    ],
    "searchTabs": [
        {"label": "All", "filter": "Type(*)"},
        {"label": "Pages", "filter": "Type:(Page)"},
        {"label": "Events", "filter": "Type:(Event)"},
        {"label": "Images", "filter": "Type:(Image)"},
        {"label": "Files", "filter": "Type:(File)"},
    ],
}


class IKitconceptSolrSettings(Interface):
    config = JSONField(
        title=_("label_solr_config", default="Solr Config"),
        description=_("help_solr_config", default="Solr endpoint configuration"),
        required=True,
        schema=CONFIG_SCHEMA,
        default=DEFAULT_CONFIG,
        missing_value={"fieldList": [], "searchTabs": []},
    )

    rag_enabled = schema.Bool(
        title=_("label_rag_enabled", default="AI search enabled"),
        description=_(
            "help_rag_enabled",
            default=(
                "Turn the RAG based AI search on or off. The feature also"
                " requires the LLM endpoint to be configured through the"
                " KITCONCEPT_SOLR_LLM_URL (and optionally"
                " KITCONCEPT_SOLR_LLM_TOKEN) environment variables."
            ),
        ),
        required=False,
        default=False,
    )

    time_allowed = schema.Int(
        title=_("label_time_allowed", default="Time limit of the Solr queries"),
        description=_(
            "help_time_allowed",
            default=(
                "The time limit of the Solr queries of the search services,"
                " in milliseconds. Without a value the default of the"
                " package applies (30 seconds). The limit cannot be"
                " switched off."
            ),
        ),
        required=False,
        default=None,
        min=1,
    )
