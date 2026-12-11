import { SearchConditionsField } from './SearchConditionsField';
import { useCallback, useMemo } from 'react';
import { bToA, aToB } from './base64Helpers';
import { useVocabs } from './vocabs/useVocab';
import {
  FACET_KEY_CONTAINS,
  FACET_KEY_MORE,
  FACET_KEY_SELECTED,
} from './facetConditionKeys';

const emptyArray = [];

function isEmpty(obj) {
  for (const prop in obj) {
    if (Object.hasOwn(obj, prop)) {
      return false;
    }
  }
  return true;
}

export const encodeConditionTree = (conditionTree) =>
  isEmpty(conditionTree) ? '' : bToA(JSON.stringify(conditionTree));

export const decodeConditionTree = (encoded, { catchError } = {}) => {
  if (encoded) {
    try {
      return JSON.parse(aToB(encoded));
    } catch (exc) {
      if (catchError) {
        // eslint-disable-next-line no-console
        console.warn(
          `Ignored broken facet_conditions value [${encoded}] [${exc.message}]`,
        );
      } else {
        throw exc;
      }
    }
  }
  return {};
};

const prunedField = (fieldName, v) =>
  isEmpty(v) ? undefined : { [fieldName]: v };

export const pruneConditionTree = (conditionTree) =>
  Object.entries(conditionTree).reduce(
    (condition, [fieldName, field]) => ({
      ...condition,
      ...prunedField(fieldName, {
        ...prunedField(
          FACET_KEY_SELECTED,
          Object.entries(field[FACET_KEY_SELECTED] || {}).reduce(
            (fieldC, [value, checked]) => ({
              ...fieldC,
              ...(checked ? { [value]: true } : undefined),
            }),
            {},
          ),
        ),
        ...(field[FACET_KEY_CONTAINS]
          ? { [FACET_KEY_CONTAINS]: field[FACET_KEY_CONTAINS] }
          : undefined),
        ...(field[FACET_KEY_MORE] ? { [FACET_KEY_MORE]: true } : undefined),
      }),
    }),
    {},
  );

export const SearchConditions = ({
  groupSelect,
  facetFields,
  vocabularies = emptyArray,
  conditionTree = {},
  setConditionTree = () => {},
}) => {
  facetFields = facetFields || [];

  const vocabData = useVocabs(
    vocabularies.length > 0 ? vocabularies : emptyArray,
  );
  const hasVocab = useMemo(
    () =>
      vocabularies.reduce((acc, v) => {
        acc[v.field] = true;
        return acc;
      }, {}),
    [vocabularies],
  );

  const setCondition = useCallback(
    (fieldName, value, checked) =>
      setConditionTree((conditionTree) => ({
        ...conditionTree,
        [fieldName]: {
          ...(conditionTree[fieldName] || {}),
          [FACET_KEY_SELECTED]: {
            ...(conditionTree[fieldName]?.[FACET_KEY_SELECTED] || {}),
            [value]: checked,
          },
        },
      })),
    [setConditionTree],
  );

  const setContains = useCallback(
    (fieldName, contains) =>
      setConditionTree((conditionTree) => ({
        ...conditionTree,
        [fieldName]: {
          ...(conditionTree[fieldName] || {}),
          [FACET_KEY_CONTAINS]: contains,
        },
      })),
    [setConditionTree],
  );

  const setMore = useCallback(
    (fieldName, more) =>
      setConditionTree((conditionTree) => ({
        ...conditionTree,
        [fieldName]: {
          ...(conditionTree[fieldName] || {}),
          [FACET_KEY_MORE]: more(conditionTree[fieldName]?.[FACET_KEY_MORE]),
        },
      })),
    [setConditionTree],
  );

  return useMemo(
    () =>
      facetFields.length > 0 ? (
        <div className="searchConditions ui">
          {facetFields.map(([fieldDef, values], index) => {
            const vocabDef = vocabularies.find(
              (v) => v.field === fieldDef.name,
            );
            const vocabItems = vocabDef
              ? vocabData[vocabDef.name] || emptyArray
              : emptyArray;
            return (
              <SearchConditionsField
                key={index}
                fieldDef={fieldDef}
                values={values}
                vocabItems={vocabItems}
                hasVocab={!!hasVocab[fieldDef.name]}
                conditionTree={conditionTree}
                setCondition={setCondition}
                setContains={setContains}
                setMore={setMore}
              />
            );
          })}
        </div>
      ) : null,
    // vocabData comes from useSelector(..., shallowEqual) in useVocabs,
    // so its identity only changes when some vocabulary's items change:
    // it works as a single dependency. (Spreading its values here made
    // the deps array grow as vocabularies loaded, which React warns
    // about: the deps array size must stay constant between renders.)
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [JSON.stringify(facetFields), conditionTree, vocabData],
  );
};
