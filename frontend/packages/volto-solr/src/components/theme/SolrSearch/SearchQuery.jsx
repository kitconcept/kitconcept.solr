import {
  decodeConditionTree,
  encodeConditionTree,
  pruneConditionTree,
} from './SearchConditions';
import { encodeExtraConditions } from '../../../actions/solrsearch/solrSearchSuggestions';

// Volto's tag links point to `/search?Subject=<tag>`, which the
// @solr service does not read: add the subject(s) to the encoded
// extra conditions it understands, keeping any existing conditions.
export const extraConditionsWithSubject = (extraConditions, subject) => {
  const subjects = (Array.isArray(subject) ? subject : [subject]).filter(
    (s) => s,
  );
  if (subjects.length === 0) {
    return extraConditions;
  }
  // Invalid conditions decode to {} and are dropped, the backend
  // ignores them as well.
  const conditions = decodeConditionTree(extraConditions, { catchError: true });
  return encodeExtraConditions([
    ...(Array.isArray(conditions) ? conditions : []),
    ['Subject', 'string', { in: subjects }],
  ]);
};

export const queryStateFromParams = (params) => ({
  searchword: params.SearchableText || '',
  sortOn: params.sort_on || 'relevance',
  sortOrder: params.sort_order || '',
  groupSelect: parseInt(params.group_select) || 0,
  allowLocal: (params.allow_local || '').toLowerCase() === 'true',
  local: (params.local || '').toLowerCase() === 'true',
  facetConditions: decodeConditionTree(params.facet_conditions, {
    catchError: true,
  }),
  // Passed through opaquely: consumed by the backend (the dialog's
  // filter chips arrive with it), but kept in the query state so
  // in-page interactions (sort, paging) do not drop it from the URL.
  extraConditions: params.extra_conditions || '',
  // Kept like extraConditions, so in-page interactions do not drop it.
  subject: params.Subject || '',
});

export const queryStateToParams = (queryState) => ({
  SearchableText: queryState.searchword,
  sort_on: queryState.sortOn,
  sort_order: queryState.sortOrder,
  group_select: '' + queryState.groupSelect,
  allow_local: '' + (queryState.allowLocal || false),
  local: '' + (queryState.local || false),
  facet_conditions: encodeConditionTree(
    pruneConditionTree(queryState.facetConditions),
  ),
  extra_conditions: queryState.extraConditions || '',
  ...(queryState.subject ? { Subject: queryState.subject } : {}),
});
