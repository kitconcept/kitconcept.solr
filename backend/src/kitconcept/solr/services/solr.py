from AccessControl.SecurityManagement import getSecurityManager
from collective.solr.interfaces import ISolrConnectionManager
from itertools import zip_longest
from kitconcept.solr.services.solr_highlighting_utils import SolrHighlightingUtils
from kitconcept.solr.services.solr_spellcheck import collation_params
from kitconcept.solr.services.solr_spellcheck import emptied_spellcheck
from kitconcept.solr.services.solr_spellcheck import filtered_spellcheck
from kitconcept.solr.services.solr_spellcheck import MAX_VERIFIED_WORDS
from kitconcept.solr.services.solr_spellcheck import words_to_verify
from kitconcept.solr.services.solr_utils import escape
from kitconcept.solr.services.solr_utils import exact_values_condition
from kitconcept.solr.services.solr_utils import FacetConditions
from kitconcept.solr.services.solr_utils import get_facet_fields_result
from kitconcept.solr.services.solr_utils import replace_colon
from kitconcept.solr.services.solr_utils import replace_reserved
from kitconcept.solr.services.solr_time_limit import check_time_limit
from kitconcept.solr.services.solr_time_limit import SearchTimeLimitExceeded
from kitconcept.solr.services.solr_time_limit import time_limit_params
from kitconcept.solr.services.solr_utils import SolrConfig
from kitconcept.solr.services.solr_utils_extra import SolrExtraConditions
from kitconcept.solr.services.solr_validation import quoted
from kitconcept.solr.services.solr_validation import solr_bad_request
from kitconcept.solr.services.solr_validation import validate_sort
from plone import api
from plone.app.multilingual.interfaces import ITranslatable
from plone.app.multilingual.interfaces import ITranslationManager
from plone.base.utils import base_hasattr
from plone.dexterity.content import DexterityContent
from plone.restapi.services import Service
from ZODB.POSException import ConflictError
from zExceptions import BadRequest
from zExceptions import Forbidden
from zExceptions import NotFound
from zExceptions import Unauthorized
from zope.component import queryUtility
from zope.interface import alsoProvides
from zope.publisher.http import HTTPRequest

import json
import logging
import plone.protect.interfaces
import re


def security_filter():
    user = getSecurityManager().getUser()
    roles = user.getRoles()
    if "Anonymous" in roles:
        return "allowedRolesAndUsers:Anonymous"
    roles = list(roles)
    roles.append("Anonymous")
    if base_hasattr(user, "getGroups"):
        groups = [f"user:{x}" for x in user.getGroups()]
        if groups:
            roles = roles + groups
    roles.append(f"user:{user.getId()}")
    # Roles with spaces need to be quoted
    roles = [
        (f'"{escape(replace_colon(r))}"' if " " in r else escape(replace_colon(r)))
        for r in roles
    ]
    return f"allowedRolesAndUsers:({' OR '.join(roles)})"


logger = logging.getLogger("kitconcept.solr")

# What the lookup of a path raises when the path is wrong or when the
# user may not see what is there. Such a path is nothing to report: it
# is a typo, an old link, or content that is not public.
#
# - Unauthorized: content that the user may not view, and whatever is
#   below it; a method or a tool that needs a permission
# - Forbidden: not raised by the traversal of the content types of
#   Plone, but the other answer of Zope to "not allowed"
# - NotFound: a name that starts with an underscore, a name below a
#   method
# - KeyError: a path that does not exist, a name below a view
# - IndexError: an empty name in the path ("folder//page")
# - AttributeError: a view or a namespace that does not exist
#   ("@@nosuchview", "++nosuch++x")
WRONG_PATH_ERRORS = (
    Unauthorized,
    Forbidden,
    NotFound,
    KeyError,
    IndexError,
    AttributeError,
)


def text_query(query: str) -> str:
    """The Solr query for a search text.

    Both escaping and lowercasing reserved words is essential against
    injection attacks. We only lowercase AND, OR, NOT, but keep e.g.
    and or And. Also only lowercase a full word, and keep OReo intact.

    An empty search text searches all terms.
    """
    query = query.strip()
    term = f"({escape(replace_reserved(query))})" if query else "*"
    return (
        f"+(Title:{term}^5 OR Description:{term}^2 OR id:{term}^0.75 "
        f"OR text_prefix:{term}^0.75 OR text_suffix:{term}^0.75 "
        f"OR default:{term} OR body_text:{term} OR SearchableText:{term} "
        f"OR Subject:{term} OR searchwords:({term})^1000) -showinsearch:False"
    )


# The fields in which a word is looked up as a whole: the field that Solr
# builds the spellcheck dictionary from, and the analyzed text fields.
WHOLE_WORD_FIELDS = (
    "suggest",
    "Description",
    "default",
    "body_text",
    "SearchableText",
)


def whole_word_query(word: str) -> str:
    """The Solr query for the documents that have the word as a whole.

    `word` is a word of the spellcheck dictionary. The query for a
    search text splits some of these words (at a dot, an underscore, an
    @, between letters and digits), and then it finds a document that
    has only one of the parts. Here the word is looked up as the term
    that it is in the dictionary, and it is not analyzed again. The
    dictionary has only the titles: a word that is found in another
    text of a document counts as well, if it is a whole term there.

    The word is a quoted value, so nothing in it is query syntax.
    """
    terms = " OR ".join(
        f"{{!term f={field} v={quoted(word)}}}" for field in WHOLE_WORD_FIELDS
    )
    return f"+({terms}) -showinsearch:False"


re_relative_path = re.compile("^/+")
re_is_excluding = re.compile("/$")


class SolrSearch(Service):
    context: DexterityContent
    request: HTTPRequest
    _facet_conditions: FacetConditions | None = None
    _extra_conditions: SolrExtraConditions | None = None

    def _language_settings(self) -> tuple[bool, str]:
        lang = self.request.form.get("lang")
        # search in multilingual path_prefix by default - unless lang is specified
        is_multilinqual_txt = self.request.form.get(
            "is_multilingual", "true" if lang is None else "false"
        )
        is_multilingual = is_multilinqual_txt.lower() == "true"
        if lang and is_multilingual:
            raise BadRequest(
                "Property 'lang` and `is_multilingual` are mutually exclusive"
            )
        return is_multilingual, lang

    def _path_prefix(self, portal_path: list[str]) -> str:
        """Get the path prefix for the search."""

        if not (path_prefix := self.request.form.get("path_prefix", "")):
            # The path_prefix can optionally be used, but the root url is
            # used as default, in case path_prefix is undefined.
            context_path_segments = self.context.getPhysicalPath()
            # Acuqire relative path
            path_prefix_segments = context_path_segments[len(portal_path) :]
            path_prefix = "/".join(path_prefix_segments)
        return path_prefix

    def _translation_paths(self, folder) -> list[str]:
        """The paths of the folder and of its translations.

        Only of the translations that the user may view: the paths
        make the filter of the search, and a translation that the user
        may not view has nothing below it that the user finds.
        """
        paths = ["/".join(folder.getPhysicalPath())]
        if not ITranslatable.providedBy(folder):
            # Untranslated
            return paths
        # Not with get_translations of the translation manager: in some
        # versions it raises Unauthorized if the user may not view one
        # of the translations, with its id in the message, and in the
        # others it returns them all, whatever the user may see.
        catalog = api.portal.get_tool("portal_catalog")
        brains = catalog.unrestrictedSearchResults(
            TranslationGroup=ITranslationManager(folder).query_canonical()
        )
        check_permission = getSecurityManager().checkPermission
        for brain in brains:
            path = brain.getPath()
            if path not in paths and check_permission(
                "View", brain._unrestrictedGetObject()
            ):
                paths.append(path)
        return paths

    def _traverse(self, relative_path: str):
        """The content of the site at the path, or None.

        None if there is nothing at the path, if the user may not see
        what is there, if it is not content (a view, a method...) or
        if it is not in the site: the caller cannot tell these cases
        apart.
        """
        try:
            obj = self.context.restrictedTraverse(relative_path)
        except ConflictError:
            raise
        except WRONG_PATH_ERRORS:
            return None
        except Exception:
            # A general catch, because the answer must not depend on
            # the path in any way: the search answers the same for a
            # path that does not exist and for one that the user may
            # not see. An error that escaped here would make the one
            # path that raises it distinguishable from all the others.
            # Nothing is expected to get here: it is logged, so it
            # can be found and fixed.
            logger.exception(
                "Unexpected error in the lookup of the path prefix [%r]",
                relative_path,
            )
            return None
        if not base_hasattr(obj, "getPhysicalPath"):
            return None
        portal_path = api.portal.get().getPhysicalPath()
        if tuple(obj.getPhysicalPath()[: len(portal_path)]) != tuple(portal_path):
            return None
        return obj

    def _group_select(self, solr_config: SolrConfig) -> int | None:
        group_select = self.request.form.get("group_select")
        if group_select is not None:
            try:
                group_select = int(group_select)
            except ValueError as exc:
                raise BadRequest(
                    "Property 'group_select` must be an integer, if specified"
                ) from exc
        elif len(solr_config.filters) > 0:
            # By default select group 0 (unless there are no filters defined)
            group_select = 0
        return group_select

    @property
    def facet_conditions(self) -> FacetConditions:
        """Get the facet conditions from the request."""
        if self._facet_conditions is None:
            raw_value = self.request.form.get("facet_conditions")
            self._facet_conditions = FacetConditions.from_encoded(raw_value)
        return self._facet_conditions

    @property
    def extra_conditions(self) -> SolrExtraConditions:
        """Get the extra conditions from the request."""
        raw_value = self.request.form.get("extra_conditions")
        return SolrExtraConditions.from_encoded(raw_value)

    def _facet_fields(
        self, solr_config: SolrConfig, group_select: int | None
    ) -> list[dict]:
        """Get the facet fields to be used in the query."""
        facet_fields = (
            solr_config.select_facet_fields(group_select)
            if group_select is not None
            else []
        )
        return facet_fields

    def _base_query(
        self,
        solr_config: SolrConfig,
        query: str,
        facet_fields: list[dict],
        group_select: int | None,
        start,
        rows,
        sort,
        highlighting_utils: SolrHighlightingUtils,
        spellcheck: bool,
        collate: bool,
    ) -> dict:
        """Create a base query for the Solr search."""
        # Search
        #  q: query parameter
        # fq: the "filter query" parameter allows to restrict the search by filtering
        #     the results
        #     we use the fq param to enforce the allowedRolesAndUsers filter criteria
        # hl: enable highlighting (if set to true)
        # hl.fl: specify the fields to highlight, field needs to have stored=true in
        #     solconf.xml
        # hl.fragsize: set in search.py in collective.solr with 'highlight_fragsize'
        #     param
        # fl: the "field list" parameter defines which fields to include in the response
        # facet: enable faceting (if set to true)
        # facet.field: the fields to facet on
        #
        # Importance:
        #
        # - Title * 5
        # - Description * 2
        # - SearchableText * 1
        # - default * 1
        # - body_text * 1
        # - Subject * 1
        # - ID * 0,75
        # - Text Prefix * 0,75
        # - Text Suffix * 0,75
        # - Text Substring * 0,5
        # - searchwords * 1000
        d = {
            "q": text_query(query),
            "wt": "json",
            "hl": "true" if query.strip() and highlighting_utils.enabled else "false",
            "hl.fl": highlighting_utils.fields,
            # RAG chunk documents carry no indexed text fields, so they
            # cannot match the query above; the filter is defense in
            # depth to keep them out of search results in any case.
            "fq": [security_filter(), "-is_rag_chunk:true"],
            "fl": solr_config.field_list,
            "facet": "true",
            "facet.contains.ignoreCase": "true",
            "facet.field": [
                f"{self.facet_conditions.ex_field_facet(info['name'])}{info['name']}"
                for info in facet_fields
            ],
            "spellcheck": "on" if spellcheck else "off",
            "spellcheck.collate": "true" if collate else "false",
        }
        if spellcheck and collate:
            d.update(collation_params())
        if start is not None:
            d["start"] = start
        if rows is not None:
            d["rows"] = rows
        if sort is not None:
            d["sort"] = sort

        if group_select is not None:
            d["fq"] = d["fq"] + [solr_config.select_condition(group_select)]
            ex_all_facets = self.facet_conditions.ex_all_facets(
                extending=["typefilter"]
            )
            d["facet.query"] = [
                f"{ex_all_facets}{filter_condition}"
                for filter_condition in solr_config.filters
            ]
        return d

    def search_solr(self, query: dict) -> dict:
        """Search Solr for the given query."""
        # Get the solr connection
        manager = queryUtility(ISolrConnectionManager)
        manager.setSearchTimeout()
        connection = manager.getConnection()
        with solr_bad_request():
            raw_result = connection.search(**query, **time_limit_params()).read()
        result = json.loads(raw_result)
        header = result.get("responseHeader")
        check_time_limit(header)
        if isinstance(header, dict):
            # Solr echoes the parameters of the request: the query and
            # the filters that the service built. They are not part of
            # the answer of the service.
            header.pop("params", None)
        return result

    def spellcheck_counts(
        self, words: list[str], query: dict
    ) -> tuple[dict[str, int], set[str]]:
        """What the user finds for each of the words.

        Returns how many documents the user finds with a search for
        each word, and the words that the user finds as a whole: a
        search also finds a document that has only a part of the word.

        One request for all of them: two facet queries for each word,
        the query that the service sends for a search text and the one
        for the whole word, counted over what the filters of the search
        leave. The permission filter is one of them, so these are the
        documents of the user.
        """
        keys = {f"w{index}": word for index, word in enumerate(words)}
        whole_keys = {f"whole{index}": word for index, word in enumerate(words)}
        result = self.search_solr(
            query={
                "q": "*:*",
                "fq": query["fq"],
                "rows": 0,
                "wt": "json",
                "facet": "true",
                "facet.query": [
                    f"{{!key={key}}}{text_query(word)}" for key, word in keys.items()
                ]
                + [
                    f"{{!key={key}}}{whole_word_query(word)}"
                    for key, word in whole_keys.items()
                ],
            }
        )
        counted = result["facet_counts"]["facet_queries"]
        counts = {word: int(counted[key]) for key, word in keys.items()}
        whole_words = {word for key, word in whole_keys.items() if int(counted[key])}
        return counts, whole_words

    def verify_spellcheck(self, result: dict, query: dict) -> None:
        """Leave in the spellcheck part only what the user can find.

        If the words cannot be verified, nothing of them is passed on:
        the search result is returned without suggestions.
        """
        spellcheck = result.get("spellcheck")
        if not isinstance(spellcheck, dict):
            return
        try:
            words = words_to_verify(spellcheck)[:MAX_VERIFIED_WORDS]
            counts, whole_words = (
                self.spellcheck_counts(words, query) if words else ({}, set())
            )
            result["spellcheck"] = filtered_spellcheck(spellcheck, counts, whole_words)
        except ConflictError:
            raise
        except Exception:
            logger.warning(
                "The spellcheck suggestions could not be verified and are left out",
                exc_info=True,
            )
            result["spellcheck"] = emptied_spellcheck(spellcheck)

    def enhance_result(
        self,
        result: dict,
        solr_config,
        portal_path: str,
        facet_fields,
        keep_full_solr_response: bool,
        group_select,
        highlighting_utils: SolrHighlightingUtils,
    ) -> dict:
        """Enhance the Solr search result."""
        # Add portal path to the result. This can be used by
        # the front-end to calculate the @id from the path_string
        # for each item.
        result["portal_path"] = portal_path
        # Add the group counts in order. Needed because the
        # facet_queries dictionary will not preserve key order, when
        # marshalled to the client.
        # Also add the faces labels next to the corresponding counts.
        result["facet_groups"] = list(
            zip_longest(
                solr_config.labels,
                result["facet_counts"]["facet_queries"].values(),
            )
        )
        result["facet_fields"] = get_facet_fields_result(
            result["facet_counts"]["facet_fields"],
            facet_fields,
            self.facet_conditions.more_dict(facet_fields, multiplier=1),
        )
        # Add highlighting information to the result
        highlighting_utils.enhance_items(
            result.get("response", {}).get("docs", []),
            result.get("highlighting", {}),
        )
        result["vocabularies"] = solr_config.vocabularies
        # Solr response is pruned of the unnecessary parts, unless explicitly requested.
        if not keep_full_solr_response:
            result.pop("facet_counts", None)
            result.pop("highlighting", None)
        # Embellish result with supplemental information for the front-end
        if group_select is not None:
            layouts = solr_config.select_layouts(group_select)
            result["layouts"] = layouts
        return result

    def reply(self):
        try:
            return self._reply()
        except SearchTimeLimitExceeded as exc:
            # No partial result: it would miss documents, and all of
            # the facet counts and the highlighting.
            self.request.response.setStatus(503)
            return {"error": {"type": "SearchTimeLimitExceeded", "message": str(exc)}}

    def _reply(self):
        solr_config = SolrConfig()
        form: dict = self.request.form
        # Disable CSRF protection
        if "IDisableCSRFProtection" in dir(plone.protect.interfaces):
            alsoProvides(self.request, plone.protect.interfaces.IDisableCSRFProtection)

        query = form.get("q", "")
        start = form.get("start")
        rows = form.get("rows")
        sort = form.get("sort")
        if isinstance(sort, list | tuple):
            # A repeated parameter: Solr reads the first one only.
            sort = sort[0] if sort else None
        if sort is not None:
            sort = validate_sort(sort)
        keep_full_solr_response = (
            form.get("keep_full_solr_response", "").lower() == "true"
        )
        spellcheck = form.get("spellcheck", "").lower() == "true"
        collate = form.get("collate", "").lower() == "true"

        is_multilingual, lang = self._language_settings()
        portal = api.portal.get()
        portal_path_segments = portal.getPhysicalPath()
        portal_path = "/".join(portal_path_segments)
        path_prefix = self._path_prefix(portal_path_segments)

        group_select = self._group_select(solr_config)
        facet_fields = self._facet_fields(solr_config, group_select)
        highlighting_utils = SolrHighlightingUtils(solr_config)

        d = self._base_query(
            solr_config,
            query,
            facet_fields,
            group_select,
            start,
            rows,
            sort,
            highlighting_utils,
            spellcheck,
            collate,
        )

        if path_prefix:
            is_excluding = re_is_excluding.search(path_prefix)
            if is_multilingual:
                # All the translation folders have to be queried, if the
                # multilingual option is selected. (By default.)
                relative_path = re_relative_path.sub("", path_prefix)
                folder = self._traverse(relative_path)
                if folder is None:
                    # Nothing there that the user may see: the given
                    # path is searched as it is, like without the
                    # multilingual option. A path that does not exist
                    # and one that the user may not see thus give the
                    # same answer: no error, and the documents below
                    # the path that the user may see, if any.
                    path_list = [
                        "/".join(filter(None, [portal_path, relative_path.rstrip("/")]))
                    ]
                else:
                    path_list = self._translation_paths(folder)
            else:
                # Not multilingual. Search stricly in the given path.
                if is_excluding:
                    path_prefix = path_prefix[:-1]
                path_list = [portal_path + path_prefix]
            # The path is filtered by a term, not by a prefix query:
            # path_parents holds the path of a document and the paths
            # of all its parents, as complete values. So `/something`
            # does not match `/something-else`, and the length of the
            # path does not matter (Solr answers a prefix query of a
            # thousand characters with a 500, a stack overflow in
            # Lucene). The path is quoted, so it stays one value.
            if is_excluding:
                # Expressions with a trailing / will exclude the
                # parent folder and include everything else. Each
                # clause is complete in itself, so that the clauses of
                # several paths can be ORed.
                path_expr = [
                    f"(+path_parents:{quoted(path)} -path_string:{quoted(path)})"
                    for path in path_list
                ]
            else:
                path_expr = [f"path_parents:{quoted(path)}" for path in path_list]
            if len(path_expr) > 0:
                d["fq"] = d["fq"] + ["(" + " OR ".join(path_expr) + ")"]
        # Not tagged, so the tab and facet counts follow these filters.
        for param, fieldname in (("portal_type", "Type"), ("subject", "Subject")):
            condition = exact_values_condition(fieldname, form.get(param), param)
            if condition:
                d["fq"] = d["fq"] + [condition]
        if lang:
            # Quoted: the language is one value of this filter, and
            # a reserved word (AND, OR, NOT) is no query syntax.
            d["fq"] = d["fq"] + [f"Language:{quoted(lang)}"]

        d["fq"] = d["fq"] + self.facet_conditions.field_conditions_solr

        # Apply extra conditions (date-range, string filters)
        d["fq"] = d["fq"] + self.extra_conditions.query_list()

        d.update(self.facet_conditions.contains_query)
        d.update(self.facet_conditions.more_query(facet_fields, multiplier=2))

        # Run search
        result = self.search_solr(query=d)
        self.verify_spellcheck(result, d)

        # Replace result with "Did you mean" response, if there are no results
        # and it's requested by the collate parameter
        if (
            result["response"]["numFound"] == 0
            and "spellcheck" in result
            and "collations" in result["spellcheck"]
            and len(result["spellcheck"]["collations"]) > 1
            and collate
        ):
            collation = result["spellcheck"]["collations"][1]
            d["q"] = collation["collationQuery"]
            result = self.search_solr(query=d)
            self.verify_spellcheck(result, d)
            result["collation_misspellings"] = collation["misspellingsAndCorrections"]

        # Enhance the result
        result = self.enhance_result(
            result,
            solr_config,
            portal_path,
            facet_fields,
            keep_full_solr_response,
            group_select,
            highlighting_utils,
        )
        return result
