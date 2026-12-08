// Tag links: Volto links a keyword (tag) of a page to
// `/search?Subject=<tag>`. The search page lists the content with that
// keyword only, and keeps the keyword during the in-page interactions.
context('Search Acceptance Tests (Subject tag links)', () => {
  const api_url = 'http://localhost:55001/plone';
  const auth = { user: 'admin', pass: 'secret' };

  const createPublished = ({ id, title, subjects, effective }) => {
    cy.createContent({
      contentType: 'Document',
      contentId: id,
      contentTitle: title,
      contentSubjects: subjects,
      contentEffective: effective,
      path: '',
    });
    cy.request({
      method: 'POST',
      url: `${api_url}/${id}/@workflow/publish`,
      headers: { Accept: 'application/json' },
      auth,
    });
  };

  // Waits for the response of the next search request, so that the
  // list is checked on the new result and not on the previous one.
  // Also checks the parameters of the request: name -> all its values.
  const waitForSearch = (expected) => {
    cy.wait('@solr').then(({ request, response }) => {
      const params = new URL(request.url).searchParams;
      Object.entries(expected).forEach(([name, values]) => {
        expect(params.getAll(name), name).to.deep.eq(values);
      });
      expect(response.statusCode).to.eq(200);
    });
  };

  // The titles of the result list, in order.
  const resultTitles = ($summaries) =>
    $summaries.toArray().map((el) => el.innerText);

  // Note: the total above the list only shows with a search word, so
  // the list itself and the counts of the tabs are checked.
  const expectResults = (titles) => {
    cy.get('.tileItem .summary').should(($summaries) => {
      expect(resultTitles($summaries)).to.deep.eq(titles);
    });
  };

  // The same, when the order of the list does not matter.
  const expectResultsInAnyOrder = (titles) => {
    cy.get('.tileItem .summary').should(($summaries) => {
      expect(resultTitles($summaries).sort()).to.deep.eq([...titles].sort());
    });
  };

  // All the values of a parameter of the URL, compared as a whole.
  const expectParamInUrl = (name, values) => {
    cy.location('search').should((search) => {
      expect(new URLSearchParams(search).getAll(name)).to.deep.eq(values);
    });
  };

  const sortBy = (label) => {
    cy.get('#sort_by .react-select__control').click();
    cy.contains(label).click();
  };

  // Sorts the list twice and checks it each time, with the filters the
  // search requests must carry. The content is newer the later its title
  // is in the alphabet, so the two orders are the reverse of each other:
  // the list changes at least once, whatever its order was before.
  const expectKeptWhenSorting = (filters, titlesAlphabetically) => {
    sortBy('Date (newest first)');
    waitForSearch({ ...filters, sort: ['effective desc'] });
    expectResults([...titlesAlphabetically].reverse());

    sortBy('Alphabetically');
    waitForSearch({ ...filters, sort: ['sortable_title asc'] });
    expectResults(titlesAlphabetically);
  };

  beforeEach(() => {
    // Docker compose setup requires host: solr-acceptance
    cy.setRegistry('collective.solr.host', 'solr-acceptance');
    cy.setRegistry('collective.solr.active', true);
    cy.setRegistry('collective.solr.use_tika', true);
    cy.reindexSolr();
    // content
    createPublished({
      id: 'alpha-chemie',
      title: 'Alpha Chemie',
      subjects: ['Chemie', 'Große Übersicht'],
      effective: '2018-01-21T08:00:00',
    });
    createPublished({
      id: 'alpha-physik',
      title: 'Alpha Physik',
      subjects: ['Physik', 'R&D #1'],
      effective: '2018-02-21T08:00:00',
    });
    cy.createContent({
      contentType: 'File',
      contentId: 'chemie-file',
      contentTitle: 'Mid Chemie file',
      contentSubjects: ['Chemie'],
      contentEffective: '2018-03-21T08:00:00',
      path: '',
    });
    createPublished({
      id: 'untagged',
      title: 'Untagged page',
      effective: '2018-04-21T08:00:00',
    });
    createPublished({
      id: 'zeta-chemie',
      title: 'Zeta Chemie',
      subjects: ['Chemie', 'Große Übersicht'],
      effective: '2018-05-21T08:00:00',
    });
    cy.autologout();
    // Only the search service: not `@solr-suggest`, nor `@rag-search`.
    cy.intercept({ method: 'GET', pathname: /\/@solr$/ }).as('solr');
  });
  afterEach(() => {
    cy.clearSolr();
  });

  it('lists only the content with the keyword, and keeps it when sorting', function () {
    // No search term: the keyword alone makes it a search.
    cy.visit('/search?Subject=Chemie');
    waitForSearch({ 'subject:list': ['Chemie'] });

    expectResultsInAnyOrder(['Alpha Chemie', 'Mid Chemie file', 'Zeta Chemie']);

    // The counts of the tabs follow the keyword.
    cy.get('.searchTab').should(($div) => {
      expect($div.get(0).innerText).to.eq('All3');
      expect($div.get(1).innerText).to.eq('Pages2');
      expect($div.get(2).innerText).to.eq('Events0');
      expect($div.get(3).innerText).to.eq('Images0');
      expect($div.get(4).innerText).to.eq('Files1');
    });

    expectKeptWhenSorting({ 'subject:list': ['Chemie'] }, [
      'Alpha Chemie',
      'Mid Chemie file',
      'Zeta Chemie',
    ]);
    expectParamInUrl('Subject', ['Chemie']);
  });

  it('keeps the keyword when the tab or the search word changes', function () {
    cy.visit('/search?Subject=Chemie');
    waitForSearch({ 'subject:list': ['Chemie'] });
    expectResultsInAnyOrder(['Alpha Chemie', 'Mid Chemie file', 'Zeta Chemie']);

    cy.get('.searchTab').eq(1).click();
    waitForSearch({ 'subject:list': ['Chemie'], group_select: ['1'] });
    cy.get('.searchTab').eq(1).should('have.class', 'active');
    expectResultsInAnyOrder(['Alpha Chemie', 'Zeta Chemie']);
    expectParamInUrl('Subject', ['Chemie']);

    // 'Alpha Physik' matches the search word, but has not the keyword.
    cy.get('.search-input input').type('alpha');
    // The submit button only: the suggestions, once open, hold a button too.
    cy.get('.search-input .searchbox > button').click();
    waitForSearch({
      'subject:list': ['Chemie'],
      group_select: ['1'],
      q: ['alpha'],
    });
    expectResults(['Alpha Chemie']);
    expectParamInUrl('Subject', ['Chemie']);
    expectParamInUrl('SearchableText', ['alpha']);
    cy.get('.total-bar .results').should('have.text', '1 result for');
    cy.get('.searchTab').should(($div) => {
      expect($div.get(0).innerText).to.eq('All1');
      expect($div.get(1).innerText).to.eq('Pages1');
    });
  });

  it('the tag of a page links to its search, a keyword with a space and an umlaut', function () {
    cy.visit('/alpha-chemie');
    cy.get('.tags a').contains('Große Übersicht').click();
    waitForSearch({ 'subject:list': ['Große Übersicht'] });

    cy.location('pathname').should('eq', '/search');
    expectParamInUrl('Subject', ['Große Übersicht']);
    expectResultsInAnyOrder(['Alpha Chemie', 'Zeta Chemie']);

    expectKeptWhenSorting({ 'subject:list': ['Große Übersicht'] }, [
      'Alpha Chemie',
      'Zeta Chemie',
    ]);
    expectParamInUrl('Subject', ['Große Übersicht']);
  });

  it('keeps a portal_type of the URL when sorting', function () {
    const filters = { 'subject:list': ['Chemie'], portal_type: ['Page'] };
    cy.visit('/search?Subject=Chemie&portal_type=Page');
    waitForSearch(filters);
    expectResultsInAnyOrder(['Alpha Chemie', 'Zeta Chemie']);

    expectKeptWhenSorting(filters, ['Alpha Chemie', 'Zeta Chemie']);
    expectParamInUrl('Subject', ['Chemie']);
    expectParamInUrl('portal_type', ['Page']);
  });

  it('keeps the keyword when paging', function () {
    // More than one page (25 items) of content with one keyword.
    const titles = Array.from(
      { length: 27 },
      (_, i) => `Batch page ${String(i + 1).padStart(2, '0')}`,
    );
    titles.forEach((title, i) => {
      createPublished({ id: `batch-${i + 1}`, title, subjects: ['Batch'] });
    });
    const pageItem = (page) =>
      cy.get(`.search-footer a[type="pageItem"][value="${page}"]`);

    cy.visit('/search?Subject=Batch');
    waitForSearch({ 'subject:list': ['Batch'], start: [] });
    cy.get('.searchTab').eq(0).should('have.text', 'All27');
    pageItem(1).should('have.class', 'active');

    cy.get('.tileItem .summary')
      .should('have.length', 25)
      .then(($summaries) => {
        const firstPage = resultTitles($summaries);
        expect(titles).to.include.members(firstPage);

        pageItem(2).click();
        waitForSearch({ 'subject:list': ['Batch'], start: ['25'] });

        // The second page has the rest of the content with the keyword.
        cy.get('.tileItem .summary').should(($rest) => {
          expect([...firstPage, ...resultTitles($rest)].sort()).to.deep.eq(
            titles,
          );
        });
      });
    pageItem(2).should('have.class', 'active');
    expectParamInUrl('Subject', ['Batch']);

    // A new sort order starts again at the first page.
    sortBy('Alphabetically');
    waitForSearch({
      'subject:list': ['Batch'],
      sort: ['sortable_title asc'],
      start: [],
    });
    expectResults(titles.slice(0, 25));
    pageItem(1).should('have.class', 'active');
    expectParamInUrl('Subject', ['Batch']);
  });

  it('several keywords, with special characters', function () {
    const subjects = ['Große Übersicht', 'R&D #1'];
    cy.visit(
      `/search?${subjects
        .map((subject) => `Subject=${encodeURIComponent(subject)}`)
        .join('&')}`,
    );
    waitForSearch({ 'subject:list': subjects });

    // Content with any of the keywords
    expectResultsInAnyOrder(['Alpha Chemie', 'Alpha Physik', 'Zeta Chemie']);
    cy.get('.searchTab').eq(0).should('have.text', 'All3');

    expectKeptWhenSorting({ 'subject:list': subjects }, [
      'Alpha Chemie',
      'Alpha Physik',
      'Zeta Chemie',
    ]);
    expectParamInUrl('Subject', subjects);

    // One of them alone
    cy.visit(`/search?Subject=${encodeURIComponent('R&D #1')}`);
    waitForSearch({ 'subject:list': ['R&D #1'] });
    expectResults(['Alpha Physik']);
  });
});
