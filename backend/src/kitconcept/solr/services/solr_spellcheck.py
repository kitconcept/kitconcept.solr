"""The spellcheck part of an answer, for the user who asked.

Solr builds its spellcheck dictionary from the titles of all documents:
the spellchecker knows no permissions. Its answer can therefore hold
words, and counts of documents, that come from documents the user
cannot find. Its collations do not help: Solr only checks that a
corrected query as a whole finds something, so one word that the user
can find carries along any other.

So the service verifies the words itself. It asks Solr, with the
filters of the search, how many documents the user finds for each word
that the spellcheck part would tell, and then:

- a suggestion is kept only if the user finds something for each of
  its words;
- a collation is kept only if the user finds something for each of its
  corrections;
- every frequency is the number of documents that the user finds.

What Solr sends (with ``spellcheck.extendedResults``, which the shipped
configuration sets):

- ``suggestions``: a list that alternates the typed word and an object
  with ``numFound``, ``startOffset``, ``endOffset``, ``origFreq`` and
  ``suggestion``, a list of objects with ``word`` and ``freq``. Without
  the extended results there is no ``origFreq`` and a suggestion is
  the plain word. A typed word is listed once for each place where it
  is in the query, and the word-break dictionary suggests split or
  joined forms: a typed word and a suggestion can be several words.
- ``collations``: a list that alternates the string "collation" and an
  object with ``collationQuery``, ``hits`` and
  ``misspellingsAndCorrections``, which alternates a typed word and
  its correction. A word that is spelled correctly is listed as its
  own correction, if it is in the dictionary.
"""

# How many collations Solr is asked for, and how many corrected queries
# it may try to find them. More than one, so that there are others when
# the first one cannot be used. The numbers are sent with the request:
# the answer does not depend on the Solr configuration of a site.
MAX_COLLATIONS = 4
MAX_COLLATION_TRIES = 10

# How many distinct words of one answer are verified. A typed word gets
# at most four suggestions (spellcheck.count of the shipped
# configuration), and a suggestion is one word, or two with the
# word-break dictionary: 40 covers a search with some five misspelled
# words completely. Each word is one facet query of the request that
# verifies them, so the number also limits what that request costs.
# The words beyond it are not verified, and so they are removed.
MAX_VERIFIED_WORDS = 40


def collation_params() -> dict:
    """The query parameters for a search that asks for collations."""
    return {
        "spellcheck.maxCollations": MAX_COLLATIONS,
        "spellcheck.maxCollationTries": MAX_COLLATION_TRIES,
        "spellcheck.collateExtendedResults": "true",
    }


def _pairs(items) -> list[tuple]:
    """The pairs of a list that alternates two kinds of items."""
    if not isinstance(items, list):
        return []
    return list(zip(items[::2], items[1::2], strict=False))


def _words(text) -> list[str]:
    return text.split() if isinstance(text, str) else []


def _suggested(suggestion):
    """The text of a suggestion: an object with the word, or the word."""
    if isinstance(suggestion, dict):
        return suggestion.get("word")
    return suggestion


def words_to_verify(spellcheck: dict) -> list[str]:
    """The distinct words that the spellcheck part would tell, in order."""
    found: dict[str, None] = {}
    for original, info in _pairs(spellcheck.get("suggestions")):
        if not isinstance(info, dict):
            continue
        if "origFreq" in info:
            found.update(dict.fromkeys(_words(original)))
        for suggestion in info.get("suggestion") or []:
            found.update(dict.fromkeys(_words(_suggested(suggestion))))
    for _, collation in _pairs(spellcheck.get("collations")):
        if not isinstance(collation, dict):
            continue
        for _, correction in _pairs(collation.get("misspellingsAndCorrections")):
            found.update(dict.fromkeys(_words(correction)))
    return list(found)


def _count(text, counts: dict) -> int:
    """How many documents the user finds for each of the words, at least.

    0 if there is a word that was not verified, or no word at all.
    """
    words = _words(text)
    if not words:
        return 0
    return min(counts.get(word, 0) for word in words)


def _filtered_suggestions(suggestions, counts: dict) -> list:
    result = []
    for original, info in _pairs(suggestions):
        if not isinstance(info, dict):
            continue
        kept = []
        for suggestion in info.get("suggestion") or []:
            count = _count(_suggested(suggestion), counts)
            if count == 0:
                continue
            if isinstance(suggestion, dict) and "freq" in suggestion:
                suggestion = {**suggestion, "freq": count}
            kept.append(suggestion)
        if not kept:
            continue
        info = {**info, "suggestion": kept}
        if "numFound" in info:
            info["numFound"] = len(kept)
        if "origFreq" in info:
            info["origFreq"] = _count(original, counts)
        result.extend([original, info])
    return result


def _filtered_collation(collation, counts: dict) -> dict | None:
    """The collation, or None if the user cannot find one of its words."""
    if not isinstance(collation, dict):
        # Without the extended results a collation is the corrected
        # query only: its corrections cannot be told, so not verified.
        return None
    corrections = []
    for original, correction in _pairs(collation.get("misspellingsAndCorrections")):
        found = _count(correction, counts) > 0
        if original == correction:
            # No correction: Solr lists a typed word that it has in its
            # dictionary. For a word that the user cannot find this is
            # left out, as it is for a word that is in no document.
            if not found:
                continue
        elif not found:
            return None
        corrections.extend([original, correction])
    return {**collation, "misspellingsAndCorrections": corrections}


def filtered_spellcheck(spellcheck: dict, counts: dict) -> dict:
    """The spellcheck part with only what the user can find.

    `counts` holds, for each verified word, how many documents the user
    finds for it. Nothing is added and nothing is reordered. At most
    one collation is left: the first one that can be kept.
    """
    result = dict(spellcheck)
    if "suggestions" in result:
        result["suggestions"] = _filtered_suggestions(result["suggestions"], counts)
    if "collations" in result:
        result["collations"] = []
        for name, collation in _pairs(spellcheck["collations"]):
            kept = _filtered_collation(collation, counts)
            if kept is not None:
                result["collations"] = [name, kept]
                break
    return result


def emptied_spellcheck(spellcheck: dict) -> dict:
    """The spellcheck part without suggestions and collations."""
    result = dict(spellcheck)
    for key in ("suggestions", "collations"):
        if key in result:
            result[key] = []
    return result
