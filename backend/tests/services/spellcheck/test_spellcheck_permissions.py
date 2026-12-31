"""The spellcheck part of an answer holds only what the user can find.

Solr builds the spellcheck dictionary from the titles of all
documents. A word that is only in the title of a document that the
user may not see must not come back as a suggestion or as a
correction, and no count of documents may include such a document.
The service verifies the words with one more request to Solr.
"""

from collective.solr.exceptions import SolrConnectionException
from collective.solr.solr import SolrConnection
from kitconcept.solr.services import solr as solr_module
from kitconcept.solr.services.solr import text_query
from kitconcept.solr.services.solr import whole_word_query
from kitconcept.solr.services.solr_spellcheck import MAX_COLLATION_TRIES
from kitconcept.solr.services.solr_spellcheck import MAX_COLLATIONS
from unittest import mock

import io
import json
import logging
import pytest
import re
import requests


def page(doc_id: str, title: str, text: str = "", **kw) -> dict:
    return {
        "_container": "",
        "type": "Document",
        "id": doc_id,
        "title": title,
        "blocks": {"b1": {"@type": "slate", "plaintext": text}},
        "blocks_layout": {"items": ["b1"]},
        **kw,
    }


def public(doc_id: str, title: str, text: str = "") -> dict:
    return page(doc_id, title, text, _transitions=["publish"])


@pytest.fixture(scope="class")
def contents() -> list:
    return [
        public("market-report", "Market report"),
        public("marker-pens", "Marker pens"),
        public("marked-items", "Marked items"),
        public("markets-abroad", "Markets abroad"),
        public(
            "harbour-timetable",
            "Harbour timetable",
            "The lighthouse is open on Sundays.",
        ),
        public("budget-overview", "Quarterly budget overview"),
        # Private: an anonymous user cannot find these.
        page("hidden-zanzibar", "Zanzibar restructuring plan"),
        page("hidden-harbour", "Harbour extension contract"),
        page("hidden-lighthouse", "Lighthouse acquisition"),
        page("hidden-marmot", "Marmot markup"),
    ]


# Words that are only in the titles of the private pages
HIDDEN_WORDS = [
    "zanzibar",
    "restructuring",
    "extension",
    "contract",
    "acquisition",
    "marmot",
    "markup",
]

COLLATE = [None, "false", "true"]

COLLATION_PARAMS = {
    "spellcheck.maxCollations": str(MAX_COLLATIONS),
    "spellcheck.maxCollationTries": str(MAX_COLLATION_TRIES),
    "spellcheck.collateExtendedResults": "true",
}


def tells(text: str, word: str) -> bool:
    """Is the word in the text, as a word of its own?"""
    return re.search(rf"\b{re.escape(word)}\b", text) is not None


def suggestions(data: dict) -> dict:
    """The suggested words of an answer, for each typed word."""
    items = data["spellcheck"]["suggestions"]
    result: dict = {}
    for original, info in zip(items[::2], items[1::2], strict=True):
        words = [suggestion["word"] for suggestion in info["suggestion"]]
        assert info["numFound"] == len(words)
        # a typed word is listed once for each place in the query,
        # always with the same suggestions
        assert result.setdefault(original, words) == words
    return result


def frequencies(data: dict) -> dict:
    """The frequency of each suggested word of an answer."""
    items = data["spellcheck"]["suggestions"]
    return {
        suggestion["word"]: suggestion["freq"]
        for info in items[1::2]
        for suggestion in info["suggestion"]
    }


def original_frequencies(data: dict) -> dict:
    """The frequency of each typed word of an answer."""
    items = data["spellcheck"]["suggestions"]
    return {
        original: info["origFreq"]
        for original, info in zip(items[::2], items[1::2], strict=True)
    }


def is_verification(params: dict) -> bool:
    """Is this the request that verifies the words?"""
    return "facet.query" in params and params.get("q") == "*:*"


@pytest.fixture
def requests_to_solr():
    """Record the parameters of the queries that are sent to Solr."""
    sent = []
    search = SolrConnection.search

    def recording(self, **params):
        sent.append(params)
        return search(self, **params)

    with mock.patch.object(SolrConnection, "search", recording):
        yield sent


class Base:
    @pytest.fixture(autouse=True, scope="class")
    def _init(self, request, portal_with_content, anon_request, manager_request):
        request.cls.requests = {"anonymous": anon_request, "manager": manager_request}

    def get(self, who: str, q: str, collate: str | None = None, **params):
        params = {"q": q, "spellcheck": "true", **params}
        if collate is not None:
            params["collate"] = collate
        response = self.requests[who].get("/@solr", params=params)
        assert response.status_code == 200, response.text
        return response

    def search(self, who: str, q: str, collate: str | None = None, **params) -> dict:
        return self.get(who, q, collate, **params).json()

    def count(self, who: str, word: str) -> int:
        """How many documents the user finds for a word."""
        return self.search(who, word, spellcheck="false")["response"]["numFound"]


class TestHiddenWordsAreNotSuggested(Base):
    # the search, the hidden word that Solr suggests for it, and the
    # suggestions that an anonymous user can find
    CASES = (
        ("budgte zanzibat", "zanzibar", {"budgte": ["budget"]}),
        ("harbuor extenson", "extension", {"harbuor": ["harbour"]}),
        (
            "markex zanzibat harbuor",
            "zanzibar",
            {
                "markex": ["marked", "marker", "market", "markets"],
                "harbuor": ["harbour"],
            },
        ),
        ("markpu", "markup", {"markpu": ["marked", "marker", "market"]}),
    )

    @pytest.mark.parametrize("q,hidden,visible", CASES)
    @pytest.mark.parametrize("collate", COLLATE)
    def test_anonymous(self, q, hidden, visible, collate):
        response = self.get("anonymous", q, collate)
        data = response.json()
        assert suggestions(data) == visible
        # nowhere in the answer: not in a collation, not in the
        # corrections of a search that was run again
        assert not tells(response.text, hidden)
        for word in HIDDEN_WORDS:
            assert not tells(response.text, word)

    @pytest.mark.parametrize("q,hidden,visible", CASES)
    @pytest.mark.parametrize("collate", [None, "false"])
    def test_user_who_may_see_the_pages(self, q, hidden, visible, collate):
        data = self.search("manager", q, collate)
        suggested = suggestions(data)
        assert hidden in [word for words in suggested.values() for word in words]
        for original, words in visible.items():
            assert set(words) <= set(suggested[original])

    @pytest.mark.parametrize("q,hidden,visible", CASES)
    def test_user_who_may_see_the_pages_gets_the_correction(self, q, hidden, visible):
        data = self.search("manager", q, "true")
        # nothing is found for the search as it was typed: it was run
        # again with the first collation
        assert data["response"]["numFound"] > 0
        assert hidden in data["collation_misspellings"]

    @pytest.mark.parametrize(
        "q",
        [
            "zanzibat",
            "restructurng",
            "extenson",
            "contrakt",
            "acquisiton",
            "marmto",
            "zanzibat restructurng",
            # the word-break forms
            "zanzibarplan",
            "restructuringplan",
            "zanzi bar",
        ],
    )
    @pytest.mark.parametrize("collate", COLLATE)
    def test_nothing_for_a_hidden_word_alone(self, q, collate):
        response = self.get("anonymous", q, collate)
        data = response.json()
        assert data["response"]["numFound"] == 0
        assert data["spellcheck"]["suggestions"] == []
        assert data["spellcheck"].get("collations", []) == []
        assert "collation_misspellings" not in data
        for word in HIDDEN_WORDS:
            assert not tells(response.text, word)
        # the user who may see the pages gets a suggestion
        assert suggestions(self.search("manager", q, "false"))


class TestHiddenWordLooksLikeNoWord(Base):
    """A word of a hidden title, typed as it is, tells nothing.

    The answer is the one for a word that is in no document.
    """

    @staticmethod
    def comparable(response, word: str) -> dict:
        data = json.loads(response.text.replace(word, "WORD"))
        data["responseHeader"].pop("QTime")
        return data

    @pytest.mark.parametrize(
        "hidden,absent",
        [("zanzibar", "qqqwwwee"), ("markup", "qqqwww"), ("extension", "qqqwwweee")],
    )
    @pytest.mark.parametrize(
        "pattern",
        [
            "{}",
            # with a misspelled word that the user can find: Solr lists
            # the hidden word as its own correction in the collation
            "{} budgte",
            "budgte {}",
            "{} harbuor markex",
            # and with a word that the user finds
            "{} harbour",
        ],
    )
    @pytest.mark.parametrize("collate", COLLATE)
    @pytest.mark.parametrize("full", [None, "true"])
    def test_same_answer(self, hidden, absent, pattern, collate, full):
        assert len(hidden) == len(absent)
        params = {"keep_full_solr_response": full} if full else {}
        answers = [
            self.comparable(
                self.get("anonymous", pattern.format(word), collate, **params), word
            )
            for word in (hidden, absent)
        ]
        assert answers[0] == answers[1]

    def test_search_is_run_again_without_the_hidden_word(self):
        data = self.search("anonymous", "zanzibar budgte", "true")
        assert data["response"]["numFound"] == 1
        corrections = data["collation_misspellings"]
        assert set(zip(corrections[::2], corrections[1::2], strict=True)) == {
            ("budgte", "budget")
        }

    def test_user_who_may_see_the_page_gets_the_word(self):
        data = self.search(
            "manager", "zanzibar budgte", "true", keep_full_solr_response="true"
        )
        collation = data["spellcheck"]["collations"][1]
        corrections = collation["misspellingsAndCorrections"]
        assert set(zip(corrections[::2], corrections[1::2], strict=True)) == {
            ("zanzibar", "zanzibar"),
            ("budgte", "budget"),
        }


class TestFrequencies(Base):
    """The frequencies are the numbers of documents that the user finds."""

    @pytest.mark.parametrize("who,expected", [("anonymous", 1), ("manager", 2)])
    @pytest.mark.parametrize(
        "q,word",
        [
            # in a visible and in a hidden title
            ("harbuor", "harbour"),
            # in a hidden title and in the text of a visible page
            ("lighthuose", "lighthouse"),
        ],
    )
    def test_word_of_a_visible_and_a_hidden_page(self, who, expected, q, word):
        data = self.search(who, q)
        assert suggestions(data) == {q: [word]}
        assert frequencies(data) == {word: expected}
        assert original_frequencies(data) == {q: 0}

    @pytest.mark.parametrize("who", ["anonymous", "manager"])
    @pytest.mark.parametrize(
        "q",
        [
            "harbuor",
            "markex",
            "markpu",
            "budgte zanzibat",
            "time table",
            "harbourtimetable",
            "quartely budgte",
        ],
    )
    def test_frequency_is_the_number_of_documents_found(self, who, q):
        data = self.search(who, q)
        found = frequencies(data)
        assert found
        for word, freq in found.items():
            # a suggestion of several words: at least so many for each
            assert freq == min(self.count(who, part) for part in word.split())
            assert freq > 0
        for original, freq in original_frequencies(data).items():
            assert freq == min(self.count(who, part) for part in original.split())

    def test_hidden_document_is_not_counted(self):
        for who, expected in (("anonymous", 1), ("manager", 2)):
            data = self.search(who, "harbourtimetable")
            assert frequencies(data) == {"harbour timetable": 1}
            assert self.count(who, "harbour") == expected

    def test_up_to_four_suggestions_are_kept(self):
        for who in ("anonymous", "manager"):
            data = self.search(who, "markex")
            assert suggestions(data) == {
                "markex": ["marked", "marker", "market", "markets"]
            }
            # "market" also finds the page with "markets" in its title
            assert frequencies(data) == {
                "marked": 1,
                "marker": 1,
                "market": 2,
                "markets": 1,
            }


class TestResponseForm(Base):
    @pytest.mark.parametrize("who", ["anonymous", "manager"])
    @pytest.mark.parametrize("collate", [None, "false"])
    @pytest.mark.parametrize("q", ["harbuor", "markex", "budgte zanzibat", "harbour"])
    def test_no_collations_without_collate(self, who, collate, q):
        data = self.search(who, q, collate)
        assert "collations" not in data["spellcheck"]
        assert "collation_misspellings" not in data
        assert set(data["spellcheck"]) == {"suggestions", "correctlySpelled"}

    @pytest.mark.parametrize("who", ["anonymous", "manager"])
    @pytest.mark.parametrize("q", ["time table", "harbour time table"])
    def test_one_collation_with_collate(self, who, q):
        # something is found for the search as typed: it is not run again
        data = self.search(who, q, "true")
        collations = data["spellcheck"]["collations"]
        assert len(collations) == 2
        assert collations[0] == "collation"
        assert set(collations[1]) == {
            "collationQuery",
            "hits",
            "misspellingsAndCorrections",
        }
        assert "timetable" in collations[1]["misspellingsAndCorrections"]
        assert "collation_misspellings" not in data

    @pytest.mark.parametrize("who,found", [("anonymous", 1), ("manager", 2)])
    def test_search_is_run_again_with_the_collation(self, who, found):
        data = self.search(who, "harbuor", "true")
        assert data["response"]["numFound"] == found
        corrections = data["collation_misspellings"]
        assert set(zip(corrections[::2], corrections[1::2], strict=True)) == {
            ("harbuor", "harbour")
        }
        # the answer of the second search has nothing to correct
        assert data["spellcheck"]["suggestions"] == []
        assert data["spellcheck"]["collations"] == []

    def test_no_clean_collation_no_second_search(self):
        """Each collation of Solr corrects to the hidden word somewhere."""
        data = self.search("anonymous", "markpu", "true")
        assert data["response"]["numFound"] == 0
        assert "collation_misspellings" not in data
        assert data["spellcheck"]["collations"] == []
        assert suggestions(data) == {"markpu": ["marked", "marker", "market"]}

    def test_later_clean_collation_is_used(self):
        """The first collation has a hidden word: the next clean one is taken."""
        search = SolrConnection.search
        clean = {
            "collationQuery": text_query("marked"),
            "hits": 1,
            "misspellingsAndCorrections": ["markpu", "marked"],
        }
        seen = []

        def with_a_clean_collation(self, **params):
            response = search(self, **params)
            if "markpu" not in params["q"]:
                return response
            data = json.loads(response.read())
            collations = data["spellcheck"]["collations"]
            seen.append(list(collations[1::2]))
            collations.extend(["collation", clean])
            return io.BytesIO(json.dumps(data).encode())

        with mock.patch.object(SolrConnection, "search", with_a_clean_collation):
            response = self.get("anonymous", "markpu", "true")
        # what Solr sent: collations, each with the hidden word
        assert seen and seen[0]
        for collation in seen[0]:
            assert "markup" in collation["misspellingsAndCorrections"]
        data = response.json()
        assert data["collation_misspellings"] == ["markpu", "marked"]
        assert [doc["Title"] for doc in data["response"]["docs"]] == ["Marked items"]
        assert not tells(response.text, "markup")

    def test_spellcheck_off(self):
        for who in ("anonymous", "manager"):
            for q in ("harbuor", "harbour", "budgte zanzibat"):
                for collate in COLLATE:
                    data = self.search(who, q, collate, spellcheck="false")
                    assert "spellcheck" not in data
                    assert "collation_misspellings" not in data


class TestRequestsToSolr(Base):
    @pytest.mark.parametrize("who", ["anonymous", "manager"])
    @pytest.mark.parametrize("collate", COLLATE)
    @pytest.mark.parametrize("q", ["harbuor", "harbour", "markpu", "budgte zanzibat"])
    def test_spellcheck_off_is_one_request(self, requests_to_solr, who, collate, q):
        self.search(who, q, collate, spellcheck="false")
        assert len(requests_to_solr) == 1
        (params,) = requests_to_solr
        assert params["spellcheck"] == "off"
        for name in COLLATION_PARAMS:
            assert name not in params

    @pytest.mark.parametrize("who", ["anonymous", "manager"])
    @pytest.mark.parametrize("collate", COLLATE)
    @pytest.mark.parametrize("q", ["harbour", "budget", "", "qqqwwweee"])
    def test_nothing_to_verify_is_one_request(self, requests_to_solr, who, collate, q):
        data = self.search(who, q, collate)
        assert data["spellcheck"]["suggestions"] == []
        assert len(requests_to_solr) == 1

    @pytest.mark.parametrize("who", ["anonymous", "manager"])
    @pytest.mark.parametrize("collate", [None, "false"])
    @pytest.mark.parametrize("q", ["harbuor", "markpu", "budgte zanzibat", "zanzibat"])
    def test_words_to_verify_are_two_requests(self, requests_to_solr, who, collate, q):
        self.search(who, q, collate)
        assert len(requests_to_solr) == 2
        main, verification = requests_to_solr
        assert not is_verification(main)
        assert is_verification(verification)
        assert main["spellcheck"] == "on"
        assert main["spellcheck.collate"] == "false"
        for name in COLLATION_PARAMS:
            assert name not in main

    @pytest.mark.parametrize(
        "who,q,expected",
        [
            # the search, the verification, the search with the collation
            ("anonymous", "harbuor", 3),
            ("manager", "harbuor", 3),
            ("manager", "budgte zanzibat", 3),
            ("manager", "markpu", 3),
            ("anonymous", "zanzibar budgte", 3),
            # no collation that can be used: the search and the verification
            ("anonymous", "markpu", 2),
            ("anonymous", "budgte zanzibat", 2),
            # Solr has no collation, but suggestions: the same
            ("anonymous", "zanzibat", 2),
            # something is found: the search is not run again
            ("anonymous", "time table", 2),
            # nothing to verify
            ("anonymous", "harbour", 1),
            ("anonymous", "zanzibar", 1),
        ],
    )
    def test_requests_with_collate(self, requests_to_solr, who, q, expected):
        self.search(who, q, "true")
        assert len(requests_to_solr) == expected
        main = requests_to_solr[0]
        assert main["spellcheck.collate"] == "true"
        assert {name: str(main[name]) for name in COLLATION_PARAMS} == COLLATION_PARAMS
        assert [is_verification(params) for params in requests_to_solr] == [
            False,
            True,
            False,
        ][:expected]

    @pytest.mark.parametrize("who", ["anonymous", "manager"])
    def test_verification_request(self, requests_to_solr, who):
        self.search(who, "markex zanzibat", path_prefix="/", lang="en")
        main, verification = requests_to_solr
        # the same filters as the search: the permissions and the others
        assert verification["fq"] == main["fq"]
        assert len(main["fq"]) >= 4
        assert verification["rows"] == 0
        assert verification["timeAllowed"] == main["timeAllowed"]
        # each word once with the query of the service for a search
        # text, and once with the query for the whole word
        words = [
            "markex",
            "marked",
            "marker",
            "market",
            "markets",
            "zanzibat",
            "zanzibar",
        ]
        assert verification["facet.query"] == [
            f"{{!key=w{index}}}{text_query(word)}" for index, word in enumerate(words)
        ] + [
            f"{{!key=whole{index}}}{whole_word_query(word)}"
            for index, word in enumerate(words)
        ]

    def test_limit_of_the_words(self, requests_to_solr):
        with mock.patch.object(solr_module, "MAX_VERIFIED_WORDS", 3):
            data = self.search("anonymous", "markex harbuor")
        verification = requests_to_solr[1]
        # two facet queries for each word
        assert len(verification["facet.query"]) == 2 * 3
        # the typed word and the first two suggestions were verified:
        # the others are left out
        assert suggestions(data) == {"markex": ["marked", "marker"]}


class TestVerificationFails(Base):
    """Without the verification nothing of the words is passed on."""

    @staticmethod
    def failing(error):
        search = SolrConnection.search

        def func(self, **params):
            if is_verification(params):
                if error is None:
                    # Solr gives up the query at the time limit
                    header = {"status": 0, "partialResults": True}
                    return io.BytesIO(json.dumps({"responseHeader": header}).encode())
                raise error
            return search(self, **params)

        return mock.patch.object(SolrConnection, "search", func)

    @pytest.mark.parametrize(
        "error",
        [
            SolrConnectionException(500, "Server Error", ""),
            SolrConnectionException(400, "Bad Request", ""),
            ConnectionRefusedError(61, "Connection refused"),
            None,
        ],
        ids=["Solr error", "Solr rejects", "connection error", "time limit"],
    )
    @pytest.mark.parametrize("who", ["anonymous", "manager"])
    @pytest.mark.parametrize("collate", COLLATE)
    @pytest.mark.parametrize("q", ["harbuor", "budgte zanzibat", "harbour extenson"])
    def test_no_suggestions(self, requests_to_solr, caplog, error, who, collate, q):
        expected = self.search(who, q, spellcheck="false")["response"]
        del requests_to_solr[:]
        with self.failing(error), caplog.at_level(logging.WARNING):
            response = self.get(who, q, collate)
        data = response.json()
        # the search result itself
        assert data["response"] == expected
        assert data["spellcheck"]["suggestions"] == []
        if collate == "true":
            assert data["spellcheck"]["collations"] == []
        else:
            assert "collations" not in data["spellcheck"]
        assert "correctlySpelled" in data["spellcheck"]
        # the search is not run again
        assert "collation_misspellings" not in data
        assert len(requests_to_solr) == 1
        # no word as a suggestion or as a correction
        for word in ("harbour", "budget", *HIDDEN_WORDS):
            assert f'"{word}"' not in response.text
        warnings = [
            record
            for record in caplog.records
            if record.name == "kitconcept.solr" and record.levelno >= logging.WARNING
        ]
        assert len(warnings) == 1
        assert "could not be verified" in warnings[0].getMessage()

    @pytest.mark.parametrize("q", ["harbuor", "budgte zanzibat", "harbour"])
    @pytest.mark.parametrize("collate", COLLATE)
    def test_no_log_in_the_normal_case(self, caplog, q, collate):
        with caplog.at_level(logging.INFO, logger="kitconcept.solr"):
            self.search("anonymous", q, collate)
        assert [r for r in caplog.records if r.name == "kitconcept.solr"] == []


class TestWordsThatTheTextFieldsSplit(Base):
    """A word is verified as a whole, not by one of its parts.

    The dictionary keeps a word with a digit, a dot, an underscore or
    an @ in it. The text fields split it, so a search for it also finds
    a document that has only one of the parts.
    """

    @pytest.fixture(scope="class")
    def contents(self) -> list:
        return [
            # Public: one part of a word that is in a private title...
            public("voucher-overview", "Voucher overview"),
            public("orchard-visit", "Orchard visit"),
            public("meadow-walk", "Meadow walk"),
            public("miller-family", "Miller family"),
            # ...and words of the same kind in public titles
            public("budget-overview", "Quarterly budget overview"),
            public("tariff", "Tariff2031 overview"),
            public("lantern", "Lantern.festival overview"),
            public("pebble", "Pebble_garden overview"),
            public("contact", "Write to office@example.com"),
            # Private: an anonymous user cannot find these.
            page("hidden-voucher", "Voucher2031 conditions"),
            page("hidden-orchard", "Orchard.project agenda"),
            page("hidden-meadow", "Meadow_falcon agenda"),
            page("hidden-contact", "Write to robin.miller@example.org"),
            page("hidden-tariff", "Tariff2031 agenda"),
        ]

    HIDDEN = (
        "voucher2031",
        "orchard.project",
        "meadow_falcon",
        "robin.miller@example.org",
    )

    # the search, and the hidden word that Solr suggests for it
    CASES = (
        # a misspelling
        ("voucher2032", "voucher2031"),
        ("orchard.projekt", "orchard.project"),
        ("meadow_falcno", "meadow_falcon"),
        ("robin.miler@example.org", "robin.miller@example.org"),
        # a beginning
        ("vouch", "voucher2031"),
        ("orchar", "orchard.project"),
        ("orchard.pro", "orchard.project"),
        ("meado", "meadow_falcon"),
        ("meadow_fal", "meadow_falcon"),
        ("robin", "robin.miller@example.org"),
        # with another misspelled word, that the user can find
        ("voucher2032 budgte", "voucher2031"),
        ("meadow_falcno budgte", "meadow_falcon"),
    )

    @staticmethod
    def suggested(data: dict) -> set:
        return {word for words in suggestions(data).values() for word in words}

    @pytest.mark.parametrize("q,hidden", CASES)
    @pytest.mark.parametrize("collate", COLLATE)
    def test_anonymous(self, q, hidden, collate):
        response = self.get("anonymous", q, collate)
        assert not self.suggested(response.json()) & set(self.HIDDEN)
        # nowhere in the answer: not in a collation, not in the
        # corrections of a search that was run again
        for word in self.HIDDEN:
            assert word not in response.text.lower()

    @pytest.mark.parametrize("q,hidden", CASES)
    def test_user_who_may_see_the_pages(self, q, hidden):
        assert hidden in self.suggested(self.search("manager", q))

    @pytest.mark.parametrize("q,hidden", CASES)
    def test_requests(self, requests_to_solr, q, hidden):
        self.search("anonymous", q)
        assert [is_verification(params) for params in requests_to_solr] == [False, True]

    @pytest.mark.parametrize("hidden", HIDDEN)
    @pytest.mark.parametrize("pattern", ["{}", "{} budgte"])
    @pytest.mark.parametrize("collate", COLLATE)
    def test_typed_exactly(self, hidden, pattern, collate):
        """Solr lists a word of its dictionary as its own correction."""
        data = self.search("anonymous", pattern.format(hidden), collate)
        assert hidden not in self.suggested(data)
        for collation in data["spellcheck"].get("collations", [])[1::2]:
            assert hidden not in collation["misspellingsAndCorrections"]
        assert hidden not in data.get("collation_misspellings", [])

    @pytest.mark.parametrize("who", ["anonymous", "manager"])
    @pytest.mark.parametrize(
        "q,word",
        [
            ("budgte", "budget"),
            ("vouche", "voucher"),
            ("orchar", "orchard"),
            ("meado", "meadow"),
            ("tariff2032", "tariff2031"),
            ("lantern.festivel", "lantern.festival"),
            ("pebble_gardne", "pebble_garden"),
            ("offic", "office@example.com"),
        ],
    )
    def test_words_that_the_user_finds_are_suggested(self, who, q, word):
        data = self.search(who, q)
        assert word in self.suggested(data)
        # the frequency stays the number of documents that a search finds
        assert frequencies(data)[word] == self.count(who, word) > 0

    @pytest.mark.parametrize("who", ["anonymous", "manager"])
    def test_correction_with_the_whole_word(self, who):
        data = self.search(who, "tariff2032", "true")
        corrections = data["spellcheck"]["collations"][1]["misspellingsAndCorrections"]
        assert set(corrections) == {"tariff2032", "tariff2031"}

    @pytest.mark.parametrize(
        "word",
        [
            # each has a part that a search finds
            'voucher"}',
            'voucher"',
            "voucher\\",
            'voucher\\"}',
            "voucher'}",
            'voucher"}OR{!term',
            'voucher")OR(suggest:voucher',
            'voucher"}voucher{!lucene',
            "suggest:voucher",
            "{!lucene}voucher",
            "voucher)OR(voucher",
            "voucher*",
            "voucher~1",
            "+voucher",
            # and other syntax
            "*",
            "*:*",
            "$q",
            "[*",
            '"',
            "\\",
        ],
    )
    def test_word_is_no_query_syntax(self, requests_to_solr, word):
        """Whatever Solr suggests, the word is looked up as it is."""
        search = SolrConnection.search

        def with_the_word(self, **params):
            response = search(self, **params)
            if is_verification(params):
                return response
            data = json.loads(response.read())
            info = data["spellcheck"]["suggestions"][1]
            info["suggestion"] = [
                {"word": word, "freq": 1},
                {"word": "voucher", "freq": 1},
            ]
            return io.BytesIO(json.dumps(data).encode())

        with mock.patch.object(SolrConnection, "search", with_the_word):
            data = self.search("anonymous", "vouche")
        # The words were verified: the other one is still suggested.
        assert self.suggested(data) == {"voucher"}


class TestPageNotShownInTheSearch(Base):
    """A page with `showinsearch` switched off does not make a word pass."""

    @pytest.fixture(scope="class")
    def contents(self) -> list:
        return [
            public("compass-overview", "Compass overview"),
            public("not-shown", "Compass2031 agenda"),
        ]

    @pytest.fixture(scope="class", autouse=True)
    def _not_shown(self, _init, portal_with_content, solr_port):
        update = {
            "UID": portal_with_content["not-shown"].UID(),
            "showinsearch": {"set": False},
        }
        response = requests.post(
            f"http://localhost:{solr_port}/solr/plone/update?commit=true",
            json=[update],
            timeout=30,
        )
        assert response.status_code == 200, response.text

    @pytest.mark.parametrize("who", ["anonymous", "manager"])
    @pytest.mark.parametrize("q", ["compass2032", "compas"])
    def test_word_is_not_suggested(self, requests_to_solr, who, q):
        response = self.get(who, q)
        assert "compass2031" not in response.text.lower()
        # Solr did suggest it: it was verified
        assert any("compass2031" in x for x in requests_to_solr[1]["facet.query"])
