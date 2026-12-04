import {
  extraConditionsWithSubject,
  queryStateFromParams,
  queryStateToParams,
} from './SearchQuery';
import { aToB, bToA } from './base64Helpers';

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
        local: true,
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
        local: false,
        searchword: '',
        sortOn: 'relevance',
        sortOrder: '',
        subject: '',
      });
    });
    it('passes Subject through', () => {
      expect(queryStateFromParams({ Subject: 'my page' }).subject).toEqual(
        'my page',
      );
      expect(
        queryStateToParams({ facetConditions: {}, subject: 'my page' }).Subject,
      ).toEqual('my page');
    });
  });
  describe('extraConditionsWithSubject', () => {
    it('keeps extra conditions without a subject', () => {
      expect(extraConditionsWithSubject('QUJD', '')).toEqual('QUJD');
      expect(extraConditionsWithSubject(undefined, undefined)).toEqual(
        undefined,
      );
    });
    it('adds a subject condition', () => {
      expect(aToB(extraConditionsWithSubject('', 'Übersicht'))).toEqual(
        '[["Subject","string",{"in":["Übersicht"]}]]',
      );
    });
    it('adds multiple subjects', () => {
      expect(aToB(extraConditionsWithSubject('', ['a', 'b']))).toEqual(
        '[["Subject","string",{"in":["a","b"]}]]',
      );
    });
    it('appends to existing extra conditions', () => {
      const existing = bToA('[["portal_type","string",{"in":["Document"]}]]');
      expect(aToB(extraConditionsWithSubject(existing, 'a'))).toEqual(
        '[["portal_type","string",{"in":["Document"]}],' +
          '["Subject","string",{"in":["a"]}]]',
      );
    });
    it('replaces invalid extra conditions', () => {
      jest.spyOn(console, 'warn').mockImplementation(jest.fn());
      expect(aToB(extraConditionsWithSubject('not-base64!', 'a'))).toEqual(
        '[["Subject","string",{"in":["a"]}]]',
      );
      // eslint-disable-next-line no-console
      console.warn.mockRestore();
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
});
