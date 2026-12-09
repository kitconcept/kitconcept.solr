import { queryStateFromParams, queryStateToParams } from './SearchQuery';
import { bToA } from './base64Helpers';

// polyfill needed because of jsDom version used by jest
import { TextEncoder, TextDecoder } from 'util';
Object.assign(global, { TextDecoder, TextEncoder });

describe('SOLR SearchQuery', () => {
  describe('queryStateFromParams', () => {
    beforeEach(() => {
      jest.spyOn(console, 'warn').mockImplementation(jest.fn());
    });
    afterEach(() => {
      // eslint-disable-next-line no-console
      console.warn.mockRestore();
    });
    it('works', () => {
      expect(
        queryStateFromParams({
          allow_local: 'true',
          facet_conditions: bToA('{"foo":{"m":true}}'),
          group_select: '2',
          local: 'true',
          SearchableText: 'foobar',
          sort_on: 'alphabetic',
          sort_order: 'reverse',
        }),
      ).toEqual({
        allowLocal: true,
        extraConditions: '',
        facetConditions: { foo: { m: true } },
        groupSelect: 2,
        isMultilingual: '',
        local: true,
        pathPrefix: '',
        portalType: '',
        searchword: 'foobar',
        sortOn: 'alphabetic',
        sortOrder: 'reverse',
        subject: '',
      });
    });
    it('passes extra_conditions through', () => {
      expect(
        queryStateFromParams({ extra_conditions: 'QUJD' }).extraConditions,
      ).toEqual('QUJD');
      expect(
        queryStateToParams({ facetConditions: {}, extraConditions: 'QUJD' })
          .extra_conditions,
      ).toEqual('QUJD');
    });
    it('initial', () => {
      expect(queryStateFromParams({})).toEqual({
        allowLocal: false,
        extraConditions: '',
        facetConditions: {},
        groupSelect: 0,
        isMultilingual: '',
        local: false,
        pathPrefix: '',
        portalType: '',
        searchword: '',
        sortOn: 'relevance',
        sortOrder: '',
        subject: '',
      });
    });
  });
  describe('queryStateToParams', () => {
    it('works', () => {
      expect(
        queryStateToParams({
          allowLocal: true,
          extraConditions: 'QUJD',
          facetConditions: { foo: { m: true } },
          groupSelect: 2,
          local: true,
          searchword: 'foobar',
          sortOn: 'alphabetic',
          sortOrder: 'reverse',
        }),
      ).toEqual({
        allow_local: 'true',
        extra_conditions: 'QUJD',
        facet_conditions: bToA('{"foo":{"m":true}}'),
        group_select: '2',
        local: 'true',
        SearchableText: 'foobar',
        sort_on: 'alphabetic',
        sort_order: 'reverse',
      });
    });
    it('defaults ', () => {
      expect(
        queryStateToParams({
          allowLocal: false,
          facetConditions: {},
          groupSelect: 0,
          local: false,
          searchword: '',
          sortOn: 'relevance',
          sortOrder: '',
        }),
      ).toEqual({
        allow_local: 'false',
        extra_conditions: '',
        facet_conditions: '',
        group_select: '0',
        local: 'false',
        SearchableText: '',
        sort_on: 'relevance',
        sort_order: '',
      });
    });
    it('prunes condition tree', () => {
      expect(
        queryStateToParams({
          allowLocal: true,
          facetConditions: { foo: { p: 'prefix', m: false }, bar: {} },
          groupSelect: 2,
          local: true,
          searchword: 'foobar',
          sortOn: 'alphabetic',
          sortOrder: 'reverse',
        }),
      ).toEqual({
        allow_local: 'true',
        extra_conditions: '',
        facet_conditions: bToA('{"foo":{"p":"prefix"}}'),
        group_select: '2',
        local: 'true',
        SearchableText: 'foobar',
        sort_on: 'alphabetic',
        sort_order: 'reverse',
      });
    });
  });
  describe('pass-through parameters', () => {
    // The search page parses the URL parameters into the query state
    // and, on an in-page interaction, rebuilds them from the query state.
    const roundTrip = (params, change = {}) =>
      queryStateToParams({ ...queryStateFromParams(params), ...change });

    describe.each([
      ['Subject', 'subject'],
      ['portal_type', 'portalType'],
    ])('%s', (param, key) => {
      it.each([
        ['a string', 'Chemie'],
        ['a list', ['Chemie', 'Physik']],
        ['a string with special characters', 'Große Übersicht & "C++" #1 a:b'],
      ])('reads and writes %s', (_, value) => {
        expect(queryStateFromParams({ [param]: value })[key]).toEqual(value);
        expect(
          queryStateToParams({ facetConditions: {}, [key]: value })[param],
        ).toEqual(value);
      });

      it.each([
        ['a string', 'Chemie'],
        ['a list', ['Chemie', 'Physik']],
      ])('%s survives the round trip', (_, value) => {
        expect(roundTrip({ [param]: value })[param]).toEqual(value);
      });

      it.each([
        ['missing', {}],
        ['an empty string', { [param]: '' }],
        ['an empty list', { [param]: [] }],
      ])('is not written when %s', (_, params) => {
        expect(Object.keys(roundTrip(params))).not.toContain(param);
      });

      it.each([
        ['a string', 'Chemie'],
        ['a list', ['Chemie', 'Physik']],
      ])('%s survives a sort, tab or search word change', (_, value) => {
        expect(
          roundTrip(
            { [param]: value },
            { sortOn: 'alphabetic', groupSelect: 2, searchword: 'cows' },
          ),
        ).toMatchObject({
          [param]: value,
          sort_on: 'alphabetic',
          group_select: '2',
          SearchableText: 'cows',
        });
      });
    });

    describe.each([
      ['path_prefix', 'pathPrefix', '/de/folder'],
      ['is_multilingual', 'isMultilingual', 'false'],
    ])('%s', (param, key, value) => {
      it('reads and writes the value', () => {
        expect(queryStateFromParams({ [param]: value })[key]).toEqual(value);
        expect(
          queryStateToParams({ facetConditions: {}, [key]: value })[param],
        ).toEqual(value);
      });

      it('is not written when missing or empty', () => {
        expect(Object.keys(roundTrip({}))).not.toContain(param);
        expect(Object.keys(roundTrip({ [param]: '' }))).not.toContain(param);
      });

      it('survives a sort change', () => {
        expect(
          roundTrip({ [param]: value }, { sortOn: 'alphabetic' }),
        ).toMatchObject({ [param]: value, sort_on: 'alphabetic' });
      });
    });

    it('all of them survive a sort change together', () => {
      const params = {
        Subject: ['Chemie', 'Physik'],
        portal_type: 'News Item',
        path_prefix: '/de/folder',
        is_multilingual: 'false',
      };
      expect(roundTrip(params, { sortOn: 'alphabetic' })).toMatchObject({
        ...params,
        sort_on: 'alphabetic',
      });
    });
  });
});
