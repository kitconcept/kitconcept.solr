"""What is left of the spellcheck part of Solr for a user.

The answers of Solr are written out here in the forms that it sends,
with the counts of documents that the user finds for each word.
"""

from kitconcept.solr.services.solr import SolrSearch
from kitconcept.solr.services.solr import text_query
from kitconcept.solr.services.solr_spellcheck import collation_params
from kitconcept.solr.services.solr_spellcheck import emptied_spellcheck
from kitconcept.solr.services.solr_spellcheck import filtered_spellcheck
from kitconcept.solr.services.solr_spellcheck import MAX_VERIFIED_WORDS
from kitconcept.solr.services.solr_spellcheck import words_to_verify
from kitconcept.solr.services.solr_time_limit import SearchTimeLimitExceeded
from unittest import mock

import copy
import logging
import pytest


def entry(suggested: list, orig_freq: int = 0, start: int = 0) -> dict:
    """The object of a typed word, with the extended results."""
    return {
        "numFound": len(suggested),
        "startOffset": start,
        "endOffset": start + 6,
        "origFreq": orig_freq,
        "suggestion": [{"word": word, "freq": freq} for word, freq in suggested],
    }


def collation(*corrections: tuple, hits: int = 1) -> dict:
    return {
        "collationQuery": "the corrected query",
        "hits": hits,
        "misspellingsAndCorrections": [word for pair in corrections for word in pair],
    }


# The query of the search whose answer is verified
QUERY = {"q": "the query", "fq": ["the permissions", "another filter"]}

# The user finds documents for "budget" and "harbour", none for the others
COUNTS = {"budget": 3, "harbour": 1, "timetable": 2}


class TestWordsToVerify:
    def test_nothing(self):
        assert words_to_verify({}) == []
        assert words_to_verify({"suggestions": [], "correctlySpelled": True}) == []
        assert words_to_verify({"suggestions": [], "collations": []}) == []

    def test_typed_and_suggested_words_once_each_in_order(self):
        spellcheck = {
            "suggestions": [
                "budgte",
                entry([("budget", 9), ("budgie", 1)]),
                # the same typed word at another place of the query
                "budgte",
                entry([("budget", 9), ("budgie", 1)], start=30),
                "harbuor",
                entry([("harbour", 2), ("budget", 9)]),
            ]
        }
        assert words_to_verify(spellcheck) == [
            "budgte",
            "budget",
            "budgie",
            "harbuor",
            "harbour",
        ]

    def test_each_word_of_several_words(self):
        spellcheck = {
            "suggestions": [
                "harbourtimetable",
                entry([("harbour timetable", 2)]),
                "time table",
                entry([("timetable", 1)]),
            ]
        }
        assert words_to_verify(spellcheck) == [
            "harbourtimetable",
            "harbour",
            "timetable",
            "time",
            "table",
        ]

    def test_corrections_of_every_collation(self):
        spellcheck = {
            "suggestions": [],
            "collations": [
                "collation",
                collation(("budgte", "budget"), ("zanzibat", "zanzibar")),
                "collation",
                collation(("budgte", "budgie"), ("plan", "plan"), ("ab", "a b")),
            ],
        }
        assert words_to_verify(spellcheck) == [
            "budget",
            "zanzibar",
            "budgie",
            "plan",
            "a",
            "b",
        ]

    def test_without_the_extended_results(self):
        spellcheck = {
            "suggestions": [
                "budgte",
                {
                    "numFound": 2,
                    "startOffset": 0,
                    "endOffset": 6,
                    "suggestion": ["budget", "budgie"],
                },
            ],
            "collations": ["collation", "the corrected query"],
        }
        # no frequency of the typed word: it is not verified
        assert words_to_verify(spellcheck) == ["budget", "budgie"]

    @pytest.mark.parametrize(
        "spellcheck",
        [
            {"suggestions": None},
            {"suggestions": "x"},
            {"suggestions": ["budgte"]},
            {"suggestions": ["budgte", None, "x", "y"]},
            {"suggestions": ["budgte", {"suggestion": None}]},
            {"suggestions": [], "collations": {"a": 1}},
            {"suggestions": [], "collations": ["collation", {"hits": 1}]},
            {"suggestions": [], "collations": ["collation", None]},
        ],
    )
    def test_other_forms_give_no_words(self, spellcheck):
        assert words_to_verify(spellcheck) == []
        filtered = filtered_spellcheck(spellcheck, {})
        assert filtered["suggestions"] == []
        if "collations" in spellcheck:
            assert filtered["collations"] in (
                [],
                ["collation", {"hits": 1, "misspellingsAndCorrections": []}],
            )


class TestFilteredSuggestions:
    def filtered(self, suggestions: list, counts: dict | None = None) -> list:
        spellcheck = {"suggestions": suggestions, "correctlySpelled": False}
        original = copy.deepcopy(spellcheck)
        result = filtered_spellcheck(spellcheck, COUNTS if counts is None else counts)
        # the answer of Solr is not changed, the other keys are passed on
        assert spellcheck == original
        assert result["correctlySpelled"] is False
        assert set(result) == set(spellcheck)
        return result["suggestions"]

    def test_word_that_the_user_cannot_find_is_removed(self):
        assert self.filtered(["budgte", entry([("budget", 9), ("budgie", 4)])]) == [
            "budgte",
            entry([("budget", 3)]),
        ]

    def test_entry_without_a_suggestion_is_removed(self):
        suggestions = [
            "zanzibat",
            entry([("zanzibar", 1)]),
            "budgte",
            entry([("budget", 9)]),
            "zanzibat",
            entry([("zanzibar", 1)], start=40),
        ]
        assert self.filtered(suggestions) == ["budgte", entry([("budget", 3)])]

    def test_nothing_left(self):
        assert self.filtered(["zanzibat", entry([("zanzibar", 1)])]) == []
        assert self.filtered([]) == []

    def test_order_and_the_other_fields_are_kept(self):
        suggestions = [
            "markex",
            {
                **entry([("harbour", 5), ("zanzibar", 4), ("budget", 3)], start=17),
                "something": "else",
            },
        ]
        assert self.filtered(suggestions) == [
            "markex",
            {
                "numFound": 2,
                "startOffset": 17,
                "endOffset": 23,
                "origFreq": 0,
                "suggestion": [
                    {"word": "harbour", "freq": 1},
                    {"word": "budget", "freq": 3},
                ],
                "something": "else",
            },
        ]

    def test_frequencies_are_the_counts_of_the_user(self):
        # Solr counts the documents of all users: 7 and 9
        suggestions = ["harbour", entry([("budget", 9)], orig_freq=7)]
        assert self.filtered(suggestions) == [
            "harbour",
            entry([("budget", 3)], orig_freq=1),
        ]

    def test_typed_word_that_the_user_cannot_find_has_no_frequency(self):
        suggestions = ["zanzibar", entry([("budget", 9)], orig_freq=1)]
        assert self.filtered(suggestions) == [
            "zanzibar",
            entry([("budget", 3)], orig_freq=0),
        ]

    def test_suggestion_of_several_words_needs_each_word(self):
        suggestions = [
            "harbourtimetable",
            entry([("harbour timetable", 9), ("harbour zanzibar", 9)]),
            "zanzibarplan",
            entry([("zanzibar plan", 1)]),
        ]
        assert self.filtered(suggestions) == [
            "harbourtimetable",
            # at least one document for each of the words
            entry([("harbour timetable", 1)]),
        ]

    def test_typed_text_of_several_words(self):
        suggestions = ["harbour budget", entry([("timetable", 9)], orig_freq=5)]
        assert self.filtered(suggestions) == [
            "harbour budget",
            entry([("timetable", 2)], orig_freq=1),
        ]
        suggestions = ["harbour zanzibar", entry([("timetable", 9)], orig_freq=5)]
        assert self.filtered(suggestions) == [
            "harbour zanzibar",
            entry([("timetable", 2)], orig_freq=0),
        ]

    def test_word_that_was_not_verified_is_removed(self):
        suggestions = ["budgte", entry([("budget", 9), ("unverified", 4)])]
        assert self.filtered(suggestions) == ["budgte", entry([("budget", 3)])]
        assert self.filtered(suggestions, counts={}) == []

    def test_without_the_extended_results(self):
        suggestions = [
            "budgte",
            {
                "numFound": 2,
                "startOffset": 0,
                "endOffset": 6,
                "suggestion": ["zanzibar", "budget"],
            },
        ]
        assert self.filtered(suggestions) == [
            "budgte",
            {"numFound": 1, "startOffset": 0, "endOffset": 6, "suggestion": ["budget"]},
        ]


class TestFilteredCollations:
    def filtered(self, *collations: dict) -> list:
        items = [item for one in collations for item in ("collation", one)]
        spellcheck = {"suggestions": [], "collations": items}
        original = copy.deepcopy(spellcheck)
        result = filtered_spellcheck(spellcheck, COUNTS)
        assert spellcheck == original
        return result["collations"]

    def test_no_collations_key_stays_absent(self):
        assert "collations" not in filtered_spellcheck({"suggestions": []}, COUNTS)

    def test_no_collations(self):
        assert self.filtered() == []

    def test_collation_is_kept(self):
        one = collation(("budgte", "budget"), ("harbuor", "harbour"), hits=2)
        assert self.filtered(one) == ["collation", one]

    def test_collation_with_a_word_that_the_user_cannot_find_is_removed(self):
        assert self.filtered(collation(("zanzibat", "zanzibar"))) == []
        # one word that the user can find does not carry the other
        assert (
            self.filtered(collation(("budgte", "budget"), ("zanzibat", "zanzibar")))
            == []
        )
        # the same typed word, corrected differently at two places
        assert (
            self.filtered(collation(("markpu", "budget"), ("markpu", "markup"))) == []
        )

    def test_only_the_first_collation_that_can_be_kept(self):
        first = collation(("budgte", "budget"), ("zanzibat", "zanzibar"))
        second = collation(("budgte", "budget"), ("zanzibat", "harbour"))
        third = collation(("budgte", "budget"))
        assert self.filtered(first, second, third) == ["collation", second]
        assert self.filtered(second, third) == ["collation", second]
        assert self.filtered(first, first) == []

    def test_correction_of_several_words_needs_each_word(self):
        kept = collation(("harbourtimetable", "harbour timetable"))
        assert self.filtered(kept) == ["collation", kept]
        assert self.filtered(collation(("zanzibarplan", "zanzibar plan"))) == []
        assert self.filtered(collation(("harbourplan", "harbour plan"))) == []

    def test_typed_word_listed_as_its_own_correction(self):
        # a word that the user finds: as Solr sends it
        one = collation(("harbour", "harbour"), ("budgte", "budget"))
        assert self.filtered(one) == ["collation", one]
        # a word that the user cannot find: as for a word that is in
        # no document, which Solr does not list
        one = collation(("zanzibar", "zanzibar"), ("budgte", "budget"), hits=3)
        assert self.filtered(one) == [
            "collation",
            collation(("budgte", "budget"), hits=3),
        ]

    def test_collation_without_the_extended_results_is_removed(self):
        assert self.filtered("the corrected query") == []


class TestEmptiedSpellcheck:
    def test_emptied(self):
        spellcheck = {
            "suggestions": ["budgte", entry([("budget", 9)])],
            "collations": ["collation", collation(("budgte", "budget"))],
            "correctlySpelled": False,
        }
        assert emptied_spellcheck(spellcheck) == {
            "suggestions": [],
            "collations": [],
            "correctlySpelled": False,
        }
        assert emptied_spellcheck({"suggestions": ["a", {}]}) == {"suggestions": []}


class TestCollationParams:
    def test_params(self):
        assert collation_params() == {
            "spellcheck.maxCollations": 4,
            "spellcheck.maxCollationTries": 10,
            "spellcheck.collateExtendedResults": "true",
        }

    def test_limit_of_the_words(self):
        assert MAX_VERIFIED_WORDS == 40


class TestVerifySpellcheck:
    """The service asks Solr once, and only if there are words."""

    def service(self, counted: dict | Exception | None = None):
        service = SolrSearch()
        if isinstance(counted, Exception):
            service.search_solr = mock.Mock(side_effect=counted)
        else:
            service.search_solr = mock.Mock(
                return_value={"facet_counts": {"facet_queries": counted}}
            )
        return service

    def test_no_spellcheck_part(self):
        service = self.service()
        result = {"response": {"numFound": 0}}
        service.verify_spellcheck(result, QUERY)
        assert result == {"response": {"numFound": 0}}
        service.search_solr.assert_not_called()

    def test_nothing_to_verify(self):
        service = self.service()
        result = {"spellcheck": {"suggestions": [], "correctlySpelled": True}}
        service.verify_spellcheck(result, QUERY)
        assert result == {"spellcheck": {"suggestions": [], "correctlySpelled": True}}
        service.search_solr.assert_not_called()

    def test_one_request_for_all_the_words(self):
        service = self.service({"w0": 0, "w1": 3, "w2": 0})
        result = {
            "spellcheck": {
                "suggestions": [
                    "budgte",
                    entry([("budget", 9), ("budgie", 2)]),
                    "budgte",
                    entry([("budget", 9), ("budgie", 2)], start=20),
                ]
            }
        }
        service.verify_spellcheck(result, QUERY)
        service.search_solr.assert_called_once_with(
            query={
                "q": "*:*",
                "fq": ["the permissions", "another filter"],
                "rows": 0,
                "wt": "json",
                "facet": "true",
                "facet.query": [
                    "{!key=w0}" + text_query("budgte"),
                    "{!key=w1}" + text_query("budget"),
                    "{!key=w2}" + text_query("budgie"),
                ],
            }
        )
        assert result["spellcheck"]["suggestions"] == [
            "budgte",
            entry([("budget", 3)]),
            "budgte",
            entry([("budget", 3)], start=20),
        ]

    def test_word_is_escaped_in_the_request(self):
        service = self.service({"w0": 0, "w1": 0, "w2": 0, "w3": 0})
        result = {"spellcheck": {"suggestions": ["a", entry([('x") OR (*:*', 1)])]}}
        service.verify_spellcheck(result, QUERY)
        queries = service.search_solr.call_args.kwargs["query"]["facet.query"]
        assert len(queries) == 4
        assert queries[1] == "{!key=w1}" + text_query('x")')
        assert 'Title:(x\\"\\))^5' in queries[1]
        assert queries[2] == "{!key=w2}" + text_query("OR")
        assert "Title:(or)^5" in queries[2]
        assert queries[3] == "{!key=w3}" + text_query("(*:*")

    def test_limit_of_the_words(self):
        words = [f"word{index}" for index in range(MAX_VERIFIED_WORDS + 5)]
        counted = {f"w{index}": 1 for index in range(MAX_VERIFIED_WORDS)}
        service = self.service(counted)
        result = {
            "spellcheck": {
                "suggestions": [
                    "typed",
                    {"numFound": len(words), "suggestion": list(words)},
                ]
            }
        }
        service.verify_spellcheck(result, QUERY)
        queries = service.search_solr.call_args.kwargs["query"]["facet.query"]
        assert len(queries) == MAX_VERIFIED_WORDS
        # the words beyond the limit are not verified: they are removed
        assert result["spellcheck"]["suggestions"] == [
            "typed",
            {
                "numFound": MAX_VERIFIED_WORDS,
                "suggestion": words[:MAX_VERIFIED_WORDS],
            },
        ]

    @pytest.mark.parametrize(
        "error",
        [
            SearchTimeLimitExceeded(),
            OSError("connection refused"),
            KeyError("facet_counts"),
            ValueError("no JSON"),
        ],
    )
    def test_verification_fails(self, caplog, error):
        service = self.service(error)
        result = {
            "response": {"numFound": 0},
            "spellcheck": {
                "suggestions": ["budgte", entry([("budget", 9)])],
                "collations": ["collation", collation(("budgte", "budget"))],
                "correctlySpelled": False,
            },
        }
        with caplog.at_level(logging.WARNING, logger="kitconcept.solr"):
            service.verify_spellcheck(result, QUERY)
        assert result == {
            "response": {"numFound": 0},
            "spellcheck": {
                "suggestions": [],
                "collations": [],
                "correctlySpelled": False,
            },
        }
        (record,) = caplog.records
        assert record.levelno == logging.WARNING
        assert record.exc_info[1] is error

    def test_answer_without_a_count_fails(self, caplog):
        service = self.service({"w0": 1})
        result = {"spellcheck": {"suggestions": ["a", entry([("budget", 9)])]}}
        with caplog.at_level(logging.WARNING, logger="kitconcept.solr"):
            service.verify_spellcheck(result, QUERY)
        assert result == {"spellcheck": {"suggestions": []}}
        assert len(caplog.records) == 1
