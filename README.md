# kitconcept Solr 🚀

[![Built with Cookieplone](https://img.shields.io/badge/built%20with-Cookieplone-0083be.svg?logo=cookiecutter)](https://github.com/plone/cookieplone-templates/)
[![CI](https://github.com/kitconcept/kitconcept.solr/actions/workflows/main.yml/badge.svg)](https://github.com/kitconcept/kitconcept.solr/actions/workflows/main.yml)

An opinionated Solr integration for Plone.

This repository contains the 3.x version (in development) of the following packages:

| Package | Description |
| --- | --- |
| kitconcept.solr | Backend package |
| @kitconcept/volto-solr | Volto frontend package |

**If you are looking for the stable 2.x version of kitconcept.solr check the [2.x branch](https://github.com/kitconcept/kitconcept.solr/tree/2.x)**

**If you are looking for the 1.x version of kitconcept.solr check the [1.x branch](https://github.com/kitconcept/kitconcept.solr/tree/1.x)**

## Quick Start 🏁

### Prerequisites ✅

- An [operating system](https://6.docs.plone.org/install/create-project-cookieplone.html#prerequisites-for-installation) that runs all the requirements mentioned.
- [uv](https://6.docs.plone.org/install/create-project-cookieplone.html#uv)
- [nvm](https://6.docs.plone.org/install/create-project-cookieplone.html#nvm)
- [Node.js and pnpm](https://6.docs.plone.org/install/create-project.html#node-js) 22
- [Make](https://6.docs.plone.org/install/create-project-cookieplone.html#make)
- [Git](https://6.docs.plone.org/install/create-project-cookieplone.html#git)
- [Docker](https://docs.docker.com/get-started/get-docker/) (optional)

### Installation 🔧

1. Clone this repository, then change your working directory.

    ```shell
    git clone git@github.com:kitconcept/kitconcept.solr.git
    cd kitconcept.solr
    ```

2. Install this code base.

    ```shell
    make install
    ```

### Fire Up the Servers 🔥

1. Create a new Plone site on your first run.

    ```shell
    make backend-create-site
    ```

2. Start the backend at <http://localhost:8080/>.

    ```shell
    make backend-start
    ```

3. In a new shell session, start the frontend at <http://localhost:3000/>.

    ```shell
    make frontend-start
    ```

Voila! Your Plone site should be live and kicking! 🎉

### Local Stack Deployment 📦

Deploy a local Docker Compose environment that includes the following.

- Docker images for Backend and Frontend 🖼️
- A stack with a Traefik router and a PostgreSQL database 🗃️
- Accessible at [http://kitconcept.solr.localhost](http://kitconcept.solr.localhost) 🌐

Run the following commands in a shell session.

```shell
make stack-create-site
make stack-start
```

And... you're all set! Your Plone site is up and running locally! 🚀

## Demo Site Installation 🎪

This sets up the full kitconcept.solr demo site from zero: a German
research-institute intranet (409 pages, images, example users) shipped
in this repository as a
[plone.exportimport](https://github.com/plone/plone.exportimport) dump,
indexed in Solr, with the AI (RAG) search enabled. See
`backend/src/kitconcept/solr/setuphandlers/examplecontent/README.md`
for the corpus details (curation, example users, golden questions).

### 1. Install the code base and start Solr

```shell
make install
STACK_NAME=kitconcept-solr-dev make solr-start
```

`solr-start` builds and starts the Solr and Tika containers from this
repository's configuration (Docker required).

### 2. Provide the AI credentials (optional)

The AI search connects to an LLM server (Ollama-compatible, e.g. the
kitconcept Genie). The backend picks the credentials up **from the
environment** — they are read by every backend process, so they must be
set in the shell **both when reindexing and when starting the backend**.
Keep them in a file outside the repository and source it, e.g.
`~/.config/kitconcept-solr-llm.env`:

```shell
export KITCONCEPT_SOLR_LLM_URL=https://your-llm-server.example.com
export KITCONCEPT_SOLR_LLM_TOKEN=sk-...
```

Optional overrides: `KITCONCEPT_SOLR_LLM_EMBED_MODEL`,
`KITCONCEPT_SOLR_LLM_CHAT_MODEL`, `KITCONCEPT_SOLR_LLM_EMBED_PATH`,
`KITCONCEPT_SOLR_LLM_CHAT_PATH`.

The feature degrades gracefully: it is available only when **both** the
registry toggle is on (the `--rag-enable` reindex below) **and** the
credentials are present in the environment. Without credentials the
site works normally and the AI search silently reports unavailable
(`kitconcept.solr.rag_available` on the `@site` endpoint). Never commit
the credentials.

### 3. Create the German site and import the example content

```shell
DELETE_EXISTING=1 SITE_DEFAULT_LANGUAGE=de make backend-create-site
make import-example-content
```

The import uses the stock `plone-importer` of plone.exportimport on the
dump shipped in this repository. The site default language **must** be
`de` — the importer downgrades every object's language to the site
default when `de` is not among the site's available languages.

### 4. Index the content in Solr

With AI search (source the credentials first):

```shell
source ~/.config/kitconcept-solr-llm.env
make solr-activate-and-reindex-with-rag-clear
```

Without AI search: `make solr-activate-and-reindex-clear`.

### 5. Start the servers

```shell
source ~/.config/kitconcept-solr-llm.env   # when using AI search
make backend-start
# in a second shell:
make frontend-start
```

The demo site is at <http://localhost:3000/>. Logins: `admin`/`admin`,
plus the fictional corpus users (shared password `intranet-demo-2026`),
notably `f.meier` — a plain Member used to demonstrate
permission-trimmed search and AI answers.

### Importing content from external sources 🧳

`make import-example-content` (the stock importer) is the daily
workflow for the bundled dump — but it **crashes on content whose
portal type is not installed** on the target site. For one-time imports
of richer dumps — e.g. content exported from a kitconcept.intranet site
with its custom types (Person, Organisational Unit, Location) — use the
robust variant, which skips such items and reports them:

```shell
cd backend
make import-content-robust IMPORT_CONTENT_FOLDER=/path/to/dump
```

The dump path is a plone.exportimport base directory (containing
`content/` and optionally `principals.json`, `relations.json`, …).

To re-export the current site's content back into this repository as
the bundled example content (after editing the demo site):

```shell
make backend-update-example-content
```

The bundled corpus itself is regenerable from the preserved source
pipeline (raw crawl of the origin site + `transform_corpus.py`, kept
outside this repository), which can also produce a native-blocks
variant for the kitconcept.intranet distribution.

## Project structure 🏗️

This monorepo consists of the following distinct sections:

- **backend**: Houses the API and Plone installation, utilizing pip instead of buildout, and includes a policy package named kitconcept.solr.
- **frontend**: Contains the React (Volto) package.
- **devops**: Encompasses Docker stack, Ansible playbooks, and cache settings.
- **docs**: Scaffold for writing documentation for your project.
- **solr**: Base SOLR image to be used in Plone projects.

### Why this structure? 🤔

- All necessary codebases to run the site are contained within the repository (excluding existing add-ons for Plone and React).
- Specific GitHub Workflows are triggered based on changes in each codebase (refer to .github/workflows).
- Simplifies the creation of Docker images for each codebase.
- Demonstrates Plone installation/setup without buildout.

## Code quality assurance 🧐

To check your code against quality standards, run the following shell command.

```shell
make check
```

### Format the codebase

To format and rewrite the code base, ensuring it adheres to quality standards, run the following shell command.

```shell
make format
```

| Section | Tool | Description | Configuration |
| --- | --- | --- | --- |
| backend | Ruff | Python code formatting, imports sorting  | [`backend/pyproject.toml`](./backend/pyproject.toml) |
| backend | `zpretty` | XML and ZCML formatting  | -- |
| frontend | ESLint | Fixes most common frontend issues | [`frontend/.eslintrc.js`](.frontend/.eslintrc.js) |
| frontend | prettier | Format JS and Typescript code  | [`frontend/.prettierrc`](.frontend/.prettierrc) |
| frontend | Stylelint | Format Styles (css, less, sass)  | [`frontend/.stylelintrc`](.frontend/.stylelintrc) |

Formatters can also be run within the `backend` or `frontend` folders.

### Linting the codebase

or `lint`:

 ```shell
make lint
```

| Section | Tool | Description | Configuration |
| --- | --- | --- | --- |
| backend | Ruff | Checks code formatting, imports sorting  | [`backend/pyproject.toml`](./backend/pyproject.toml) |
| backend | Pyroma | Checks Python package metadata  | -- |
| backend | check-python-versions | Checks Python version information  | -- |
| backend | `zpretty` | Checks XML and ZCML formatting  | -- |
| frontend | ESLint | Checks JS / Typescript lint | [`frontend/.eslintrc.js`](.frontend/.eslintrc.js) |
| frontend | prettier | Check JS / Typescript formatting  | [`frontend/.prettierrc`](.frontend/.prettierrc) |
| frontend | Stylelint | Check Styles (css, less, sass) formatting  | [`frontend/.stylelintrc`](.frontend/.stylelintrc) |

Linters can be run individually within the `backend` or `frontend` folders.

## Internationalization 🌐

Generate translation files for Plone and Volto with ease:

```shell
make i18n
```

## API Reference

### `@solr` Service

The `@solr` service provides full-text search capabilities via Solr.

**Endpoint:** `GET /@solr`

#### Parameters

| Parameter | Type | Description |
| --- | --- | --- |
| `q` | string | Search query. If empty or omitted, returns all results. |
| `start` | integer | Offset for pagination (0-based). |
| `rows` | integer | Number of results to return. |
| `sort` | string | Sort order: a comma separated list of `<field> asc` or `<field> desc` (e.g., `sortable_title asc` or `effective desc,sortable_title asc`), where the field is a field of the Solr schema or `score`. The field names follow the same rules as in `extra_conditions`. Functions and any other form are rejected with a `400 Bad Request`. Without it, or with an empty value, the results are sorted by relevance. |
| `group_select` | integer | Index of the search tab/filter group to use (0-based). Defaults to 0 if filters are configured. |
| `portal_type` | string or string[] | Filter by content type(s), matched on the `Type` field, which holds the type title (`Page`, `News Item`, `File`), not the portal type id (`portal_type=Document` finds nothing): an exact, case-sensitive match. One value (`portal_type=Page`), or several that are ORed (`portal_type:list=Page&portal_type:list=File`). |
| `subject` | string or string[] | Filter by keyword(s), matched on the `Subject` field: an exact, case-sensitive match. One value (`subject=a`), or several that are ORed (`subject:list=a&subject:list=b`). |
| `path_prefix` | string | Restrict search to a specific path. Use trailing `/` to exclude the folder itself. A path that does not exist is not an error: nothing is found. A folder that the user may not see is treated the same way: the path is searched as given, without the translations of the folder, and the documents below it that the user may see are found. |
| `lang` | string | Filter by language code: an exact match on the `Language` field. A value that is no language of a document is not an error: nothing is found. Mutually exclusive with `is_multilingual`. |
| `is_multilingual` | boolean | Search across all language folders (default: `true` unless `lang` is specified). |
| `facet_conditions` | string | Base64-encoded JSON for facet filtering, an object keyed by field name. The field names follow the same rules as in `extra_conditions`, and so does a value that does not follow the format. |
| `extra_conditions` | string | Base64-encoded JSON for date-range and string filters. |
| `spellcheck` | boolean | Enable spellcheck suggestions (`true`/`false`). Default: `false`. The suggestions only contain words that lead to results for the user, and their frequencies are the numbers of documents that the user finds. Verifying this costs one more request to Solr when a search with spellcheck has a misspelled word. |
| `collate` | boolean | Enable "did you mean" corrections when no results found (`true`/`false`). Requires `spellcheck=true`. A correction is only used if each of its words leads to results for the user. |
| `keep_full_solr_response` | boolean | Include full Solr response data including `facet_counts` and `highlighting` (default: `false`). |

#### Example Request

```bash
curl "http://localhost:8080/Plone/@solr?q=chomsky&group_select=0&rows=10"
```

All the content with a keyword, as the search page shows it for a tag link of Volto (`/search?Subject=<tag>`). No search term is needed; the value is URL-encoded:

```bash
curl "http://localhost:8080/Plone/@solr?subject=Noam%20Chomsky"
```

#### Example Response

```json
{
  "response": {
    "numFound": 3,
    "start": 0,
    "docs": [
      {
        "UID": "abc123",
        "Title": "My Document about Noam Chomsky",
        "Description": "An article about linguistics",
        "Type": "Page",
        "path_string": "/plone/mydocument",
        "highlighting": ["...about <em>Noam Chomsky</em>..."]
      }
    ]
  },
  "portal_path": "/plone",
  "facet_groups": [
    ["All", 3],
    ["Pages", 1],
    ["Events", 0],
    ["Images", 1],
    ["Files", 0]
  ],
  "facet_fields": [
    [{"name": "Subject", "label": "Keywords"}, [["linguistics", 2], ["science", 1]]]
  ],
  "layouts": null
}
```

#### Extra Conditions Format

The `extra_conditions` parameter accepts a base64-encoded JSON array of conditions:

```python
import base64
import json

# Date range filter
conditions = [
    ["start", "date-range", {"ge": "2021-01-01T00:00:00Z", "le": "2021-12-31T23:59:59Z"}]
]

# String filter (match any of the values)
conditions = [
    ["searchwords", "string", {"in": ["term1", "term2"]}]
]

encoded = base64.b64encode(json.dumps(conditions).encode()).decode()
```

Date range operators:

- `ge`: Greater than or equal (inclusive)
- `le`: Less than or equal (inclusive)
- `gr`: Greater than (exclusive)
- `ls`: Less than (exclusive)

The field name can be any field of the Solr schema. It may contain letters, digits and underscores, and, after the first character, dots and hyphens. A bound of a date range is a date (`2021-01-01T00:00:00Z`) or `NOW`, each with optional date math (`NOW/DAY-7DAYS`), a number, or `*`. The terms of a string filter are strings.

Not accepted as the field name of a condition, neither here nor in `facet_conditions`: the permission field `allowedRolesAndUsers`, the names `_query_` and `_val_` that the Solr query parser reads as queries, and `AND`, `OR`, `NOT`.

What happens with a value that does not follow this format:

- A value that is not base64-encoded JSON is ignored: the search runs without conditions (a warning is logged).
- Decoded conditions that do not follow the format above are rejected with a `400 Bad Request`.
- Conditions that follow the format but that Solr rejects (a field that is not in the schema, date math out of range) also give a `400 Bad Request`, on `@solr`, `@solr-suggest` and `@rag-search`. Without conditions in the request, `@rag-search` reports a query that Solr rejects as a Solr error, with the `error_code` `solr_unavailable`: the cause is then the configuration of the site, not the request.

---

### `@solr-suggest` Service

The `@solr-suggest` service provides autocomplete suggestions.

**Endpoint:** `GET /@solr-suggest`

#### Parameters

| Parameter | Type | Description |
| --- | --- | --- |
| `query` | string | Search term for suggestions. |
| `lang` | string | Filter by language code: an exact match on the `Language` field. A value that is no language of a document is not an error: nothing is found. Mutually exclusive with `is_multilingual`. |
| `is_multilingual` | boolean | Search across all language folders (default: `true` unless `lang` is specified). |

#### Example Request

```bash
curl "http://localhost:8080/Plone/@solr-suggest?query=chomsky"
```

#### Example Response

```json
{
  "suggestions": [
    {
      "@id": "http://localhost:8080/plone/mydocument",
      "@type": "Document",
      "title": "My Document about Noam Chomsky",
      "description": "",
      "review_state": "published",
      "type_title": "Page"
    },
    {
      "@id": "http://localhost:8080/plone/mynews",
      "@type": "News Item",
      "title": "My News Item with Noam Chomsky",
      "description": "",
      "review_state": "published",
      "type_title": "News Item"
    }
  ]
}
```

---

### `getNavigationWithExcluded` action and reducer

Currently not used from the frontend, we keep it for future implementation of the "Results breadcrumbs" feature and eventually will be removed in favor of extended redux in Volto core and plone.restapi.

### Upgrading: stricter request parameters

The search services check their request parameters more strictly than before, and some answers changed. This section is for a developer who updates the package and wants to know whether a frontend still works. The `@kitconcept/volto-solr` package of the same release only sends forms that are accepted. A custom client should be checked against the points below.

A request that is refused gets a `400 Bad Request`.

#### Conditions (`extra_conditions`, `facet_conditions`)

- **Field names** must be plain names: letters, digits and underscores, and, after the first character, dots and hyphens. Not accepted as a field name: `_query_`, `_val_`, `allowedRolesAndUsers`, `AND`, `OR`, `NOT`. Before, any text was passed on as the field name.
- **A bound of a range** is a date in the form `YYYY-MM-DDThh:mm:ssZ` (fractions of a second allowed), `NOW`, each with optional date math, a number, or `*`. Before, any text was passed on as a bound.
- Refused now, although it was tolerated before:
  - a bound with a space before or after it, a bound in quotes, a number with a plus sign, a date without leading zeros (`2021-1-1T0:0:0Z`), a word as a bound;
  - a field name with a space before or after it;
  - `extra_conditions` that is an empty object (`{}`): no conditions is an empty list (`[]`), or no parameter;
  - the text of the filter box of a facet (`p`) that is `null` or a number: it is a string, or it is left out.
- Values that do not have the form of the parameter (a row that is not `[fieldname, kind, condition]`, a `string` condition without `in`, terms that are no strings, `facet_conditions` that is no object) gave a `500` in many cases. They give a `400` now.

What to do: send the forms that are described in [Extra Conditions Format](#extra-conditions-format). The complete list of what is accepted and what is refused is the test module `backend/tests/services/condition_validation/test_input_specification.py`.

#### `sort`

Before, the value was passed on to Solr as it was. Now it is a comma separated list of `<field> asc` or `<field> desc`, where the field is a field of the schema or `score`, and the field names follow the rules of the conditions. A function as the sort (`sum(...) desc`), local parameters (`{!func}...`) and the field `allowedRolesAndUsers` are refused.

What to do: nothing, if the client sorts on fields. The letter case of the direction, the whitespace and a repeated `sort` parameter are read as before.

#### `lang`

The language is one value now, matched exactly on the `Language` field. Before, a value with several words (`en de`) matched each of the words, and some values (`AND`, `en AND`) gave an error. Now such a value is a language that no document has: nothing is found.

What to do: send one language code for each request.

#### `path_prefix`

- A path that does not exist gave an error on `@solr` (with the multilingual option, which is the default). Now nothing is found, and it is no error. The same holds for a path that is not content of the site (a view, a method), and for a path that leads out of the site.
- A folder that the user may not see is treated like a path that does not exist: the path is searched as it is given, and the translations of the folder are not searched. The documents below it that the user may see are still found.
- Of the translations of the folder, only those are searched that the user may view. This changes nothing in what is found: the user finds nothing below a translation that the user may not view.
- A path of any length is accepted. Before, a path of about a thousand characters gave a `500` on `@solr`.

What to do: nothing, unless the client relied on the error for a wrong path.

#### Error answers

A request that Solr rejects (a field that is not in the schema, a date range on a field that holds no dates) is answered with a `400` and a fixed message. Before, `@solr` and `@solr-suggest` answered with a `500`. `@rag-search` reported it in the body with the `error_code` `solr_unavailable`: it does so only for a request without conditions now, and answers with a `400` when the request has `extra_conditions`.

What to do: handle a `400` of the three services as an error of the request.

#### Answer of `@solr`

The `responseHeader` of the answer has no `params` any more. Before, it held the parameters of the Solr request that the service had built from the request: the query and the filters. The rest of the header (`status`, `QTime`) is passed on as before.

What to do: nothing, unless the client read `responseHeader.params`. What the client sent, it knows itself.

#### Time limit

The Solr queries of the services are limited to 30 seconds. Before, there was no limit. When the limit is hit, `@solr` answers with a `503`, `@solr-suggest` with no suggestions and an `error` message, `@rag-search` with the `error_code` `search_timeout`. See [Time Limit of the Solr Queries](#time-limit-of-the-solr-queries) for the answers and for how a site sets another limit.

What to do: handle a `503` of `@solr` as "try again, or search for less".

#### Spellcheck (`spellcheck`, `collate`)

Solr builds its spellcheck dictionary from the titles of all documents, also of those that the user may not see. So the service checks what Solr suggests: the suggestions, the corrections of `collate` and the frequencies only reflect what the user can find.

- A search with spellcheck costs one more request to Solr when it has a misspelled word.
- There can be fewer suggestions than before, and no "did you mean" correction, where the candidates of Solr are words that the user cannot find.
- The frequency of a word (`freq`, `origFreq`) is the number of documents that the user finds with a search for it.

Two limits of the check:

- A word that the user cannot find gets no suggestions when it is typed exactly, while a similar misspelling may get suggestions of other words.
- Solr chooses up to four candidates for a word before the check, so fewer than four suggestions may come back although more words would fit.

What to do: nothing. A client that shows the suggestions has to cope with an empty list, as before.

#### Upgrade step

The profile `kitconcept.solr:default` has an upgrade step to version `1005`. It adds the registry record `kitconcept.solr.time_allowed`, with which a site sets another time limit. Running it is optional: without the record the default limit applies.

#### Solr configuration

The `solrconfig.xml` that is shipped with the package has `enableRemoteStreaming="false"` now; it was `"true"`. This has no effect in practice: Solr 9 ignores the attribute (it logs "Ignored deprecated enableRemoteStreaming in config") and refuses requests with `stream.file` or `stream.url` unless it is started with the system property `solr.enableRemoteStreaming`, with either value of the attribute. Indexing through the package is not affected: with `use_tika`, which the package switches on, files are uploaded to Solr and not streamed.

What to do: nothing.

---

## Configuration

### Registry Settings

The `kitconcept.solr.config` registry record controls the behavior of the `@solr` service. It is a JSON object with the following structure:

```json
{
  "fieldList": [
    "UID",
    "Title",
    "Description",
    "Type",
    "effective",
    "start",
    "created",
    "end",
    "path_string",
    "mime_type",
    "location",
    "contact_email",
    "contact_phone",
    "image_scales",
    "image_field"
  ],
  "highlightingFields": [
    {"field": "content", "prop": "highlighting"},
    {"field": "Title", "prop": "highlighting_title"},
    {"field": "Description", "prop": "highlighting_description"}
  ],
  "searchTabs": [
    {
      "label": "All",
      "filter": "Type(*)"
    },
    {
      "label": "Pages",
      "filter": "Type:(Page)",
      "facetFields": [
        {"name": "Subject", "label": "Keywords"}
      ],
      "layouts": ["listing", "grid"]
    },
    {
      "label": "Events",
      "filter": "Type:(Event)"
    },
    {
      "label": "Images",
      "filter": "Type:(Image)"
    },
    {
      "label": "Files",
      "filter": "Type:(File)"
    }
  ]
}
```

#### Configuration Options

| Property | Type | Description |
| --- | --- | --- |
| `fieldList` | string[] | Solr fields to include in search results. |
| `highlightingFields` | object[] | Fields for search term highlighting. Each object has `field` (Solr field name) and `prop` (property name in response). |
| `searchTabs` | object[] | Search filter tabs/groups. |

#### Search Tab Properties

| Property | Type | Description |
| --- | --- | --- |
| `label` | string | **Required.** Display label for the tab. |
| `filter` | string | Solr filter query (e.g., `Type:(Page)` or `Type:(Page OR "News Item")`). |
| `facetFields` | object[] | Facet fields for this tab. Each object has `name` (Solr field) and `label` (display label). |
| `layouts` | string[] | Available layout options for this tab. |

### Configuring via GenericSetup

Create a file `profiles/default/registry/kitconcept.solr.interfaces.IKitconceptSolrSettings.xml`:

```xml
<?xml version="1.0" encoding="utf-8"?>
<registry xmlns:i18n="http://xml.zope.org/namespaces/i18n"
          i18n:domain="kitconcept.solr">
  <records interface="kitconcept.solr.interfaces.IKitconceptSolrSettings"
           prefix="kitconcept.solr">
    <value key="config" purge="false">{
      "fieldList": ["UID", "Title", "Description", "Type", "path_string"],
      "searchTabs": [
        {"label": "All", "filter": "Type(*)"},
        {"label": "Pages", "filter": "Type:(Page)"}
      ]
    }</value>
  </records>
</registry>
```

### Time Limit of the Solr Queries

The search services (`@solr`, `@solr-suggest`, `@rag-search`) send a time limit with their Solr queries (`timeAllowed`), so that Solr gives up a query that is too expensive. The limit is 30 seconds (`30000` milliseconds).

When Solr gives up a query at the time limit, the services do not return the partial result: `@solr` answers with a `503` and an `error` object of the type `SearchTimeLimitExceeded`, `@solr-suggest` with no suggestions and an `error` message, `@rag-search` with the `error_code` `search_timeout`.

A site can set another limit in the `kitconcept.solr.time_allowed` registry record, in the same file as above:

```xml
  <records interface="kitconcept.solr.interfaces.IKitconceptSolrSettings"
           prefix="kitconcept.solr">
    <value key="time_allowed">60000</value>
  </records>
```

The value is a whole number of milliseconds, `1` or more. The limit cannot be switched off: `0`, a negative number or a value that is not a whole number is not accepted, and the import of the profile fails. Without a value, the default of 30 seconds applies. There is no control panel for this setting.

A site that was installed with an earlier version gets the record with the upgrade step of the `kitconcept.solr:default` profile to version `1005`; until then the default applies.

---

## Solr Stack Setup

### Using the Docker Image

This repository provides a Solr Docker image preconfigured for Plone at `ghcr.io/kitconcept/solr`.

The image is published with the following tags:

| Tag | Description |
| --- | --- |
| `latest` | Latest build from the `main` branch. |
| `2.0.0a14` (release number) | Published for each release. Pin this to the same release number as the `kitconcept.solr` backend and `@kitconcept/volto-solr` frontend packages so that compatible versions are used together. |
| `sha-db2c24c` (commit SHA) | Build of a specific commit. |

For production deployments, pin the release-number tag matching the backend and frontend package versions, e.g.:

```yaml
    image: ghcr.io/kitconcept/solr:2.0.0a14
```

#### Docker Compose Example

```yaml
services:
  solr:
    image: ghcr.io/kitconcept/solr:latest
    ports:
      - "8983:8983"
    command:
      - solr-precreate
      - plone
      - /plone-config
    environment:
      SOLR_MODULES: extraction
      SOLR_OPTS: "-Dsolr.tika.url=http://tika:9998"

  tika:
    image: apache/tika:3.2.3.0-full
    ports:
      - "9998:9998"

  backend:
    image: your-plone-backend:latest
    environment:
      COLLECTIVE_SOLR_HOST: solr
      COLLECTIVE_SOLR_PORT: 8983
      COLLECTIVE_SOLR_BASE: /solr/plone
    depends_on:
      - solr
```

### Building Custom Solr Image

To customize the Solr configuration, extend the base image:

```dockerfile
FROM ghcr.io/kitconcept/solr:latest

# Copy custom configuration
COPY my-schema.xml /plone-config/conf/schema.xml
COPY my-solrconfig.xml /plone-config/conf/solrconfig.xml
```

### Environment Variables

Configure the Plone backend to connect to Solr using these environment variables:

| Variable | Description | Example |
| --- | --- | --- |
| `COLLECTIVE_SOLR_HOST` | Solr hostname | `solr` |
| `COLLECTIVE_SOLR_PORT` | Solr port | `8983` |
| `COLLECTIVE_SOLR_BASE` | Solr core path | `/solr/plone` |

### Solr Configuration Files

The Solr configuration is located in `solr/etc/conf/`:

| File | Description |
| --- | --- |
| `schema.xml` | Defines Solr fields and field types. |
| `solrconfig.xml` | Configures Solr request handlers, spellcheck, and suggest. |
| `synonyms.txt` | Synonym mappings for search. |
| `stopwords.txt` | Common words to ignore in search. |
| `mapping-FoldToASCII.txt` | Character folding for diacritics. |

## Credits

<img alt="Deutsches Zentrum für Luft- und Raumfahrt" src="https://github.com/kitconcept/kitconcept.solr/raw/main/docs/docs/_static/dlr.svg" width="230px" />

<img alt="Forschungszentrum Jülich" src="https://github.com/kitconcept/kitconcept.solr/raw/main/docs/docs/_static/fz-juelich.svg" width="200px" />

The development of this add-on has been kindly sponsored by [Forschungszentrum Jülich](https://fz-juelich.de) and the [German Aerospace Center (DLR)](https://dlr.de).

---

## Credits and acknowledgements

Generated using [Cookieplone (0.9.7)](https://github.com/plone/cookieplone) and [cookieplone-templates (4d55553)](https://github.com/plone/cookieplone-templates/commit/4d55553d61416df56b3360914b398d675b3f72a6) on 2025-07-22 19:22:17.276266. A special thanks to all contributors and supporters!
