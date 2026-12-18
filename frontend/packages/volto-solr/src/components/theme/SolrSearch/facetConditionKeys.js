// The keys of the value of a field in facet_conditions. On the wire
// they are single letters, to keep the encoded parameter small.
// MUST match the keys in the backend:
// backend/src/kitconcept/solr/services/solr_utils.py

// The selected values of the facet: an object of value -> selected
export const FACET_KEY_SELECTED = 'c';
// The text typed into the filter box of the facet: only the values
// that contain it are listed
export const FACET_KEY_CONTAINS = 'p';
// The "show more" flag: list more values of the facet
export const FACET_KEY_MORE = 'm';
