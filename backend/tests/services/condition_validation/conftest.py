"""A site with a public and a private document, and the AI search on.

The tests of this folder send request input that tries to leave its
place in the Solr query: the private document must not be reachable,
and not even detectable, through any of it.
"""

from kitconcept.solr.rag.client import LLMClient
from kitconcept.solr.rag.config import ENV_URL
from unittest import mock

import os
import pytest


DIMENSION = 768


def unit_vector(text: str) -> list[float]:
    vector = [0.0] * DIMENSION
    vector[0 if "vacation" in text.lower() else 1] = 1.0
    return vector


def page(doc_id: str, title: str, text: str, container: str = "", **kw) -> dict:
    return {
        "_container": container,
        "type": "Document",
        "id": doc_id,
        "title": title,
        "blocks": {"b1": {"@type": "slate", "plaintext": text}},
        "blocks_layout": {"items": ["b1"]},
        **kw,
    }


@pytest.fixture(scope="class")
def contents() -> list:
    return [
        page(
            "public-page",
            "Public page",
            "Employees get 30 days of vacation per year.",
            _transitions=["publish"],
        ),
        page(
            "public-folder",
            "Public folder",
            "All about vacation.",
            _transitions=["publish"],
        ),
        page(
            "inner-page",
            "Inner page",
            "Vacation requests go to the team lead.",
            container="public-folder",
            _transitions=["publish"],
        ),
        # A type that the suggestions leave out by default.
        {
            "_container": "",
            "type": "Link",
            "id": "public-link",
            "title": "Public link",
            "_transitions": ["publish"],
        },
        # Private: an anonymous user must not learn anything about it.
        page(
            "secret-page",
            "Zanzibar merger plan",
            "The vacation budget pays for the takeover.",
        ),
    ]


@pytest.fixture(scope="class")
def registry_config() -> dict:
    return {
        "collective.solr.active": 1,
        "kitconcept.solr.rag_enabled": True,
    }


@pytest.fixture(scope="class")
def mock_llm():
    """The AI search with a deterministic LLM client, no network."""
    with (
        mock.patch.dict(os.environ, {ENV_URL: "http://mock-llm.invalid"}),
        mock.patch.object(
            LLMClient,
            "embed_documents",
            lambda self, texts: [unit_vector(text) for text in texts],
        ),
        mock.patch.object(
            LLMClient, "embed_query", lambda self, text: unit_vector(text)
        ),
        mock.patch.object(
            LLMClient, "chat", lambda self, prompt, system=None: "The answer."
        ),
    ):
        yield


@pytest.fixture(scope="class")
def site(mock_llm, portal_with_content):
    return portal_with_content


def summary(response) -> tuple:
    """What a client can observe of a response of one of the services."""
    data = response.json()
    if response.status_code != 200:
        return (response.status_code,)
    if "response" in data:
        observed = (
            data["response"]["numFound"],
            sorted(doc["path_string"] for doc in data["response"]["docs"]),
            data.get("facet_groups"),
        )
    elif "suggestions" in data:
        observed = sorted(item["@id"] for item in data["suggestions"])
    else:
        observed = (
            sorted(source["@id"] for source in data["sources"]),
            data["answer"],
            data["error_code"],
        )
    return (response.status_code, observed)


@pytest.fixture(scope="class")
def get_summary(site, anon_request):
    """Send a request as an anonymous user, return what can be observed."""

    def func(path: str, params: dict) -> tuple:
        return summary(anon_request.get(path, params=params))

    return func


@pytest.fixture(scope="class")
def get_response(site, anon_request):
    def func(path: str, params: dict):
        return anon_request.get(path, params=params)

    return func
