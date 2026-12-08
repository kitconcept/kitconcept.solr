import {
  solrSearchContent,
  resetSolrSearchContent,
  copyContentForSolr,
  SOLR_SEARCH_CONTENT,
  RESET_SOLR_SEARCH_CONTENT,
  COPY_CONTENT_FOR_SOLR,
} from './solrsearch';

describe('SOLR search action', () => {
  describe('solrSearchContent', () => {
    it('should create an action to get the search results', () => {
      const text = 'cows';
      const url = '/blog';
      const action = solrSearchContent(url, { SearchableText: text });

      expect(action.type).toEqual(SOLR_SEARCH_CONTENT);
      expect(action.request.op).toEqual('get');
      expect(action.request.path).toEqual(`${url}/@solr?q=${text}&rows=25`);
    });

    describe('empty search terms', () => {
      it('if SearchableText, portal_type, review_state are all missing, no request is made and results are cleared', () => {
        const url = '/blog';
        const action = solrSearchContent(url, {});

        expect(action.type).toEqual(RESET_SOLR_SEARCH_CONTENT);
        expect(action.subrequest).toBe(null);
      });

      it('doEmptySearch option', () => {
        const url = '/blog';
        const action = solrSearchContent(url, { doEmptySearch: true });

        expect(action.type).toEqual(SOLR_SEARCH_CONTENT);
        expect(action.subrequest).toBe(null);
      });

      it('if SearchableText, portal_type, review_state are all missing, no request is made and results are cleared, with subrequest', () => {
        const url = '/blog';
        const action = solrSearchContent(url, {}, 'my-subrequest');

        expect(action.type).toEqual(RESET_SOLR_SEARCH_CONTENT);
        expect(action.subrequest).toEqual('my-subrequest');
      });

      it('if SearchableText is missing but portal_type is specified, q= will be provided', () => {
        const url = '/blog';
        const portalType = 'Document';
        const action = solrSearchContent(url, { portal_type: portalType });

        expect(action.type).toEqual(SOLR_SEARCH_CONTENT);
        expect(action.request.op).toEqual('get');
        expect(action.request.path).toEqual(
          `${url}/@solr?portal_type=${portalType}&q=&rows=25`,
        );
      });

      it('if SearchableText is missing but review_state is specified, q= will be provided', () => {
        const url = '/blog';
        const reviewState = 'published';
        const action = solrSearchContent(url, { review_state: reviewState });

        expect(action.type).toEqual(SOLR_SEARCH_CONTENT);
        expect(action.request.op).toEqual('get');
        expect(action.request.path).toEqual(
          `${url}/@solr?review_state=${reviewState}&q=&rows=25`,
        );
      });
    });

    describe('Subject (tag links)', () => {
      it('goes to the service as subject, in list form', () => {
        const action = solrSearchContent('', {
          SearchableText: 'cows',
          Subject: 'Chemie',
        });

        expect(action.type).toEqual(SOLR_SEARCH_CONTENT);
        expect(action.request.path).toEqual(
          '/@solr?subject:list=Chemie&q=cows&rows=25',
        );
      });

      it('searches without a search term, also without doEmptySearch', () => {
        const action = solrSearchContent('', { Subject: 'Chemie' });

        expect(action.type).toEqual(SOLR_SEARCH_CONTENT);
        expect(action.request.path).toEqual(
          '/@solr?subject:list=Chemie&q=&rows=25',
        );
      });

      it('supports several subjects', () => {
        const action = solrSearchContent('', { Subject: ['Chemie', 'Physik'] });

        expect(action.type).toEqual(SOLR_SEARCH_CONTENT);
        expect(action.request.path).toEqual(
          '/@solr?subject:list=Chemie&subject:list=Physik&q=&rows=25',
        );
      });

      it('keeps the other options', () => {
        const action = solrSearchContent('', {
          Subject: 'Chemie',
          portal_type: 'Document',
          extra_conditions: 'QUJD',
          group_select: '2',
          sort_on: 'sortable_title',
        });

        expect(action.request.path).toEqual(
          '/@solr?portal_type=Document&extra_conditions=QUJD&group_select=2&subject:list=Chemie&q=&rows=25&sort=sortable_title%20asc',
        );
      });
    });

    describe.each(['portal_type', 'Subject'])('%s is not set', (option) => {
      it.each([
        ['an empty string', ''],
        ['an empty list', []],
        ['a list of empty strings', ['', '']],
        ['undefined', undefined],
      ])('with %s, so it is no search', (_, value) => {
        expect(solrSearchContent('', { [option]: value }).type).toEqual(
          RESET_SOLR_SEARCH_CONTENT,
        );
      });

      it.each([
        ['a string', 'a'],
        ['a list', ['a']],
        ['a list with an empty string', ['', 'a']],
      ])('but is set with %s, so it is a search', (_, value) => {
        expect(solrSearchContent('', { [option]: value }).type).toEqual(
          SOLR_SEARCH_CONTENT,
        );
      });
    });

    describe('url-encoding of the values', () => {
      const cases = [
        ['two words', 'two%20words'],
        ['Große Übersicht', 'Gro%C3%9Fe%20%C3%9Cbersicht'],
        ['say "hi"', 'say%20%22hi%22'],
        ['R&D', 'R%26D'],
        ['#1', '%231'],
        ['C++', 'C%2B%2B'],
        ['100%', '100%25'],
        ['%26', '%2526'],
        ['a=b', 'a%3Db'],
        ['a?b', 'a%3Fb'],
        ['a/b', 'a%2Fb'],
      ];

      it.each(cases)('portal_type as a string: %s', (value, encoded) => {
        expect(
          solrSearchContent('', { portal_type: value }).request.path,
        ).toEqual(`/@solr?portal_type=${encoded}&q=&rows=25`);
      });

      it.each(cases)('portal_type as a list: %s', (value, encoded) => {
        expect(
          solrSearchContent('', { portal_type: [value, value] }).request.path,
        ).toEqual(
          `/@solr?portal_type:list=${encoded}&portal_type:list=${encoded}&q=&rows=25`,
        );
      });

      it.each(cases)('Subject as a string: %s', (value, encoded) => {
        expect(solrSearchContent('', { Subject: value }).request.path).toEqual(
          `/@solr?subject:list=${encoded}&q=&rows=25`,
        );
      });

      it.each(cases)('Subject as a list: %s', (value, encoded) => {
        expect(
          solrSearchContent('', { Subject: [value, value] }).request.path,
        ).toEqual(
          `/@solr?subject:list=${encoded}&subject:list=${encoded}&q=&rows=25`,
        );
      });
    });

    it('can be called with an option that is an array', () => {
      const text = 'cows';
      const url = '/blog';
      const portalTypes = ['Document', 'Image'];
      const action = solrSearchContent(url, {
        SearchableText: text,
        portal_type: portalTypes,
      });

      expect(action.type).toEqual(SOLR_SEARCH_CONTENT);
      expect(action.request.op).toEqual('get');
      expect(action.request.path).toEqual(
        `${url}/@solr?portal_type:list=Document&portal_type:list=Image&q=${text}&rows=25`,
      );
    });

    it('can be called with several options that are arrays', () => {
      const text = 'cows';
      const url = '/blog';
      const portalTypes = ['Document', 'Image'];
      const workflows = ['published', 'private'];
      const action = solrSearchContent(url, {
        SearchableText: text,
        portal_type: portalTypes,
        review_state: workflows,
      });

      expect(action.type).toEqual(SOLR_SEARCH_CONTENT);
      expect(action.request.op).toEqual('get');
      expect(action.request.path).toEqual(
        `${url}/@solr?portal_type:list=Document&portal_type:list=Image&review_state:list=published&review_state:list=private&q=${text}&rows=25`,
      );
    });

    it('can be called ONLY with options that are arrays', () => {
      const url = '/blog';
      const portalTypes = ['Document', 'Image'];
      const workflows = ['published', 'private'];
      const action = solrSearchContent(url, {
        portal_type: portalTypes,
        review_state: workflows,
      });

      expect(action.type).toEqual(SOLR_SEARCH_CONTENT);
      expect(action.request.op).toEqual('get');
      expect(action.request.path).toEqual(
        `${url}/@solr?portal_type:list=Document&portal_type:list=Image&review_state:list=published&review_state:list=private&q=&rows=25`,
      );
    });

    it('can be called without extra options', () => {
      const url = '/blog';
      const action = solrSearchContent(url);

      expect(action.type).toEqual(RESET_SOLR_SEARCH_CONTENT);
    });

    it('can be called with a subrequest key', () => {
      const url = '/blog';
      const portalType = 'Document';
      const action = solrSearchContent(
        url,
        { portal_type: portalType },
        'my-subrequest',
      );

      expect(action.type).toEqual(SOLR_SEARCH_CONTENT);
      expect(action.subrequest).toEqual('my-subrequest');
      expect(action.request.op).toEqual('get');
      expect(action.request.path).toEqual(
        `${url}/@solr?portal_type=${portalType}&q=&rows=25`,
      );
    });

    describe('localized search', () => {
      it('local=true', () => {
        const text = 'cows';
        const url = '/blog';
        const action = solrSearchContent(url, {
          SearchableText: text,
          local: 'true',
          path_prefix: '/foo/bar',
        });
        expect(action.type).toEqual(SOLR_SEARCH_CONTENT);
        expect(action.request.op).toEqual('get');
        expect(action.request.path).toEqual(
          `${url}/@solr?q=${text}&rows=25&path_prefix=/foo/bar`,
        );
      });

      it('local=True', () => {
        const text = 'cows';
        const url = '/blog';
        const action = solrSearchContent(url, {
          SearchableText: text,
          local: 'True',
          path_prefix: '/foo/bar',
        });
        expect(action.type).toEqual(SOLR_SEARCH_CONTENT);
        expect(action.request.op).toEqual('get');
        expect(action.request.path).toEqual(
          `${url}/@solr?q=${text}&rows=25&path_prefix=/foo/bar`,
        );
      });

      it('local=false', () => {
        const text = 'cows';
        const url = '/blog';
        const action = solrSearchContent(url, {
          SearchableText: text,
          local: 'false',
          path_prefix: '/foo/bar',
        });
        expect(action.type).toEqual(SOLR_SEARCH_CONTENT);
        expect(action.request.op).toEqual('get');
        expect(action.request.path).toEqual(`${url}/@solr?q=${text}&rows=25`);
      });

      it('local missing', () => {
        const text = 'cows';
        const url = '/blog';
        const action = solrSearchContent(url, {
          SearchableText: text,
          path_prefix: '/foo/bar',
        });
        expect(action.type).toEqual(SOLR_SEARCH_CONTENT);
        expect(action.request.op).toEqual('get');
        expect(action.request.path).toEqual(`${url}/@solr?q=${text}&rows=25`);
      });

      it('local=true, path_prefix missing', () => {
        const text = 'cows';
        const url = '/blog';
        const action = solrSearchContent(url, {
          SearchableText: text,
          local: 'true',
        });
        expect(action.type).toEqual(SOLR_SEARCH_CONTENT);
        expect(action.request.op).toEqual('get');
        expect(action.request.path).toEqual(`${url}/@solr?q=${text}&rows=25`);
      });
    });
  });

  describe('resetSolrSearchContent', () => {
    it('can be called', () => {
      const action = resetSolrSearchContent();
      expect(action.type).toEqual(RESET_SOLR_SEARCH_CONTENT);
    });

    it('can be called with a subrequest', () => {
      const action = resetSolrSearchContent('my-subrequest');

      expect(action.type).toEqual(RESET_SOLR_SEARCH_CONTENT);
      expect(action.subrequest).toEqual('my-subrequest');
    });
  });

  describe('copyContentForSolr', () => {
    it('can be called', () => {
      const action = copyContentForSolr('{CONTENT}', 'QUERY');
      expect(action.content).toEqual('{CONTENT}');
      expect(action.query).toEqual('QUERY');
      expect(action.type).toEqual(COPY_CONTENT_FOR_SOLR);
      expect(action.subrequest).toBe(null);
    });

    it('can be called with a subrequest', () => {
      const action = copyContentForSolr('{CONTENT}', 'QUERY', 'my-subrequest');
      expect(action.type).toEqual(COPY_CONTENT_FOR_SOLR);
      expect(action.content).toEqual('{CONTENT}');
      expect(action.query).toEqual('QUERY');
      expect(action.subrequest).toEqual('my-subrequest');
    });
  });
});
