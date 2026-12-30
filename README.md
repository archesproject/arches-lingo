# Welcome to Arches Lingo!

Arches Lingo is an Arches application for creating and managing thesauri and controlled vocabularies. It supports polyhierarchical thesauri, a publication lifecycle for schemes and concepts, SKOS import and export via RDF/XML, Turtle, and N-Triples, concept matching and merging, and reconciliation with OpenRefine. Arches Lingo is built on the Arches platform, an open-source software for managing cultural heritage data.

Please see the [project site](http://archesproject.org/) for more information on the Arches project. More information about Arches Lingo such as the roadmap and demos can also be found on the [Arches Lingo page](https://www.archesproject.org/lingo/).


## Requirements

Arches Lingo 1.2 requires Arches 8.2, and with it:

-   Python 3.12 or later
-   PostgreSQL 16 or later, with PostGIS
-   Elasticsearch 9
-   A Celery worker, for match detection, large imports and exports, and reference indexing (see [Celery workers](#celery-workers))


## Installation

If you are installing Arches Lingo for the first time, we strongly recommend that you install it as an Arches application into an existing (or new) project. Running Arches Lingo as a standalone project can provide some convenience if you are a developer contributing to the Arches Lingo project, but you risk conflicts when upgrading to the next version of Arches Lingo.

Install Arches Lingo using the following command:
```
pip install arches-lingo
```

For developer install instructions, see the [Developer Setup](#developer-setup-for-contributing-to-the-arches-lingo-project) section below. To upgrade an existing installation, follow the upgrade steps in the release notes for each version in the [releases](releases/) directory.


## Project Configuration

1. If you don't already have an Arches project, you'll need to create one by following the instructions in the Arches [documentation](http://archesproject.org/documentation/).

2. When your project is ready, add "arches_lingo" to INSTALLED_APPS **below** the name of your project and **above** "arches.extensions.querysets", "arches.extensions.vue_components" and "arches.extensions.controlled_lists", which new Arches 8.2 projects already list. Lingo must come before the extensions because controlled lists has its own `packages` command, and Django uses the one from the app listed first, so `packages -o import_lingo_resources` only works with Lingo first. (`pgtrigger`, which Lingo also needs, is already included in new Arches 8.2 projects.)
    ```
    INSTALLED_APPS = (
        ...
        "my_project_name",
        "arches_lingo",
        "arches.extensions.querysets",
        "arches.extensions.vue_components",
        "arches.extensions.controlled_lists",
    )
    ```

3. Set Lingo's permission framework in your project's `settings.py`, replacing the one your project was created with:
    ```
    PERMISSION_FRAMEWORK = "lingo_default_deny.LingoDefaultDenyPermissionFramework"
    ```
    It is Arches' default-deny framework with access to Lingo's resources decided by [Lingo's groups](#users-and-permissions). Under Arches' own default-deny framework, Lingo Editors can't open schemes or concepts they didn't create.

    Changing the framework requires rebuilding the search indexes (`python manage.py es reindex_database`) if your project already has data.

    Then make sure the following search settings are in your project. A project created with Arches 8.2 already has all of them. A project created with an earlier version needs them added:
    ```
    REFERENCES_INDEX_NAME = "references"
    ELASTICSEARCH_CUSTOM_INDEXES = [
        {
            "module": "arches.extensions.controlled_lists.search_indexes.reference_index.ReferenceIndex",
            "name": REFERENCES_INDEX_NAME,
            "should_update_asynchronously": True,
        }
    ]
    TERM_SEARCH_TYPES = [
        {
            "type": "term",
            "label": _("Term Matches"),
            "key": "terms",
            "module": "arches.app.search.search_term.TermSearch",
        },
        {
            "type": "concept",
            "label": _("Concepts"),
            "key": "concepts",
            "module": "arches.app.search.concept_search.ConceptSearch",
        },
        {
            "type": "reference",
            "label": _("References"),
            "key": REFERENCES_INDEX_NAME,
            "module": "arches.extensions.controlled_lists.search_indexes.reference_index.ReferenceIndex",
        },
    ]

    ES_MAPPING_MODIFIER_CLASSES = [
        "arches.extensions.controlled_lists.search.references_es_mapping_modifier.ReferencesEsMappingModifier"
    ]
    ```

    Note: the `should_update_asynchronously: True` setting requires Celery to be running. See [Celery workers](#celery-workers).

4. Next ensure arches and arches_lingo are included as dependencies in package.json
    ```
    "dependencies": {
        "arches": "archesproject/arches#semver:^v8.2.0",
        "arches_lingo": "archesproject/arches-lingo#semver:^v1.2.0"
    }
    ```

5. Update urls.py to include the arches_lingo urls
    ```
    urlpatterns = [
        path("", include("arches_lingo.urls")),
    ] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    ```

    `arches_lingo.urls` already includes `arches.urls` and the urls of the bundled querysets, vue components and controlled lists applications. A project created with Arches 8.2 adds those itself, so remove these lines from its `urls.py`; including them twice gives duplicate URL namespace warnings when Django starts:
    ```
    urlpatterns.append(path("", include("arches.extensions.querysets.urls")))
    urlpatterns.append(path("", include("arches.extensions.vue_components.urls")))
    urlpatterns.append(path("", include("arches.extensions.controlled_lists.urls")))

    urlpatterns.append(path("", include("arches.urls")))
    ```

    When Lingo runs as its own project, a fallback route serves Lingo's not-found page, with HTTP 404, for any address nothing else matches. A host project that includes Lingo's urls doesn't get this route, because it would hide every route the host lists after Lingo's. Unknown addresses there get the project's usual 404 page; if you want Lingo's instead, add the same route at the very end of your own `urlpatterns`:
    ```
    from django.urls import re_path
    from arches_lingo.utils.spa_fallback import SPA_FALLBACK_URL_NAME, build_spa_fallback_pattern
    from arches_lingo.views.root import LingoNotFoundView

    urlpatterns.append(
        re_path(build_spa_fallback_pattern(), LingoNotFoundView.as_view(), name=SPA_FALLBACK_URL_NAME)
    )
    ```

6. Configure language support

    Arches Lingo uses cookie-based language switching (via Django's `django_language` cookie) rather than URL-based language prefixes. Projects created with Arches 8.2 already include `LocaleMiddleware`. If you are running Lingo as a standalone project, or your project was created with an earlier version, ensure the following are set in your project settings:

    ```python
    MIDDLEWARE = [
        ...
        "django.middleware.locale.LocaleMiddleware",
        ...
    ]

    LANGUAGES = [
        ("en", "English"),
        # Add other languages your deployment supports, e.g.:
        # ("es", "Spanish"),
        # ("de", "German"),
    ]
    ```

    The `LANGUAGES` setting determines which languages appear in the Lingo language selector. The `django_language` cookie persists the user's language choice across sessions.

    Lingo's interface ships in English. To offer it in other languages, add translations to your project as described in [Translating Lingo](#translating-lingo).

    If you are using the language switcher, you will want to remove the following lines from near the bottom of your urls.py file as they will break language switching in Lingo:

    ```python
    if settings.SHOW_LANGUAGE_SWITCH is True:
        urlpatterns = i18n_patterns(*urlpatterns)
    ```

7. Install the arches application package (models and other data)
    ```
    python manage.py packages -o load_package -a arches_lingo --yes
    ```

8. Install and build front-end dependencies. Navigate to your project's app directory (the one with package.json) and run:
    ```
    npm install
    npm run build_development
    ```

9. Start your project:
    ```
    python manage.py runserver
    ```

10. Add users to the Lingo groups described in [Users and permissions](#users-and-permissions), and review the [optional configuration](#optional-configuration) below.


## Optional Configuration

Settings in this section go in your project's `settings.py` or `settings_local.py`. All `LINGO_*` settings are listed in the [settings reference](#settings-reference).

### Users and permissions

Lingo's permissions come from three groups, which Lingo's migrations create:

| Group | Can |
|---|---|
| Lingo Editor | Create and edit schemes and concepts, change lifecycle states, import, export, merge concepts and find matches |
| Lingo Admin | Lock and unlock schemes, add match links to and merge into concepts in locked schemes, export, see editors' names and email addresses in the edit log, and delete any match run. Admins are usually also Lingo Editors. |
| Lingo Exporter | Export schemes, concepts, concept sets and search results, without edit rights |

Signed-in users in none of these groups get a read-only view, which includes Draft schemes and concepts. Superusers have the rights of every group.

Under Lingo's permission framework, these rules also apply where core Arches shows Lingo's resources, such as its search, reports and resource editor. They cover every resource in the Scheme, Concept, Person, Group, Digital Object and Textual Work models, including ones another application created. Permissions set on individual resources in those models can add access but not take it away. Permissions set on a card in those models still apply. All other models stay default deny. A project that already has its own permission framework can subclass `LingoDefaultDenyPermissionFramework` from `arches_lingo.permissions.lingo_default_deny`.

Under Lingo's permission framework, working in the Lingo interface, including importing and exporting, needs only these groups, not the core Arches groups. Migrating RDM thesauri with the Bulk Data Manager's "Migrate to Lingo" still needs the core Resource Editor and Resource Reviewer groups.

Arches lets visitors register their own accounts while `ENABLE_USER_SIGNUP` is `True`, and the login page then links to Register. A self-registered account is a signed-in user, so it can read Draft content even while `LINGO_ALLOW_ANONYMOUS_ACCESS` is `False`. To keep unpublished vocabularies private, set `ENABLE_USER_SIGNUP = False` or point `USER_SIGNUP_GROUP` at a group with no Lingo rights and review new accounts.

To let people browse Lingo without signing in, enable anonymous (read-only) access:
```
LINGO_ALLOW_ANONYMOUS_ACCESS = True
```
When disabled (the default), all users must log in to see any Lingo content. To also let anonymous users export, set `LINGO_ALLOW_ANONYMOUS_EXPORT = True`; it has no effect unless anonymous access is enabled. Every anonymous visitor is the same Arches "anonymous" user, so anonymous visitors see each other's export notifications and download links, and nothing limits how many exports they can start. Only enable it for data you are happy for anyone to download.

### Celery workers

Lingo uses a Celery worker for:

-   **Reference indexing**, as configured by `should_update_asynchronously` above.
-   **Finding matching concepts.** Every match search runs on a worker. Without one, a search can be run from the command line with `python manage.py detect_concept_matches`. A search over a whole vocabulary can occupy a worker for tens of minutes, so on a production server consider giving it a queue of its own, so that imports and exports are not held up behind it:
    ```
    LINGO_MATCH_TASK_QUEUE = "lingo_matching"
    ```
    and start a worker for that queue alongside your usual one, e.g. `celery -A <project> worker -Q lingo_matching`. Left unset, match searches use the default queue.
-   **Large imports, exports and lifecycle changes.** Smaller ones run inside the web request; larger ones run on a worker and are refused when none is running. This covers exports of schemes, concepts, concept sets and search results, and publishing, retiring, reinstating, locking or unlocking a scheme. Where the line falls is set by:
    ```
    LINGO_IMPORT_CELERY_BYTE_SIZE_LIMIT = 1_000_000  # bytes of uploaded SKOS file; the default
    LINGO_CELERY_CONCEPT_COUNT_THRESHOLD = 1000  # concepts migrated from the RDM, exported, or in a scheme whose lifecycle state changes; the default
    ```
    An import runs at roughly 60 KB of SKOS (about 80 concepts) a second, so keep these within the time your web server allows a request to take.
-   **Match link imports**, which run within the request and are limited to 500 links when no worker is running.

See the [Arches documentation](http://archesproject.org/documentation/) for instructions on configuring and running Celery.

### OpenRefine reconciliation service

Optionally, enable the [OpenRefine](https://openrefine.org/) reconciliation service so spreadsheet data can be matched against your published vocabularies:
```
LINGO_RECONCILIATION_ENABLED = True
LINGO_RECONCILIATION_SERVICE_NAME = "My Organization Thesauri"  # defaults to "Arches Lingo"
LINGO_RECONCILIATION_RATE_LIMIT = "120/m"  # requests per client address (s, m, h or d); defaults to None (no limit)
```
- **Endpoints:** `<PUBLIC_SERVER_ADDRESS>/api/lingo/reconcile` searches every published scheme; `/api/lingo/schemes/<scheme identifier>/reconcile` is limited to one scheme, and its queries, suggestions and data extension never reach another. Published and locked schemes, and the home page, show the URL to copy into OpenRefine.
- **Access:** the service accepts anonymous, cross-origin requests even when `LINGO_ALLOW_ANONYMOUS_ACCESS` is `False`. While that setting is `False`, the links it hands out (a candidate's "view" link, the preview card's title, and concept URIs pulled in by data extension) lead to Lingo's login page for anyone not signed in.
- **What is exposed:** for published and locked concepts in published and locked schemes, anyone who can reach the server can read labels in every language, broader concepts, identifiers, URIs, exact and close matches, scope notes and definitions. Retired concepts are offered as candidates only when a query asks for them (`includeRetired`), but previews and data extension still answer for them, since a sheet may already hold their ids. Draft and editing-state concepts are never returned; requests for them get the same empty or 404 response as an unknown id.
- **Links:** set `PUBLIC_SERVER_ADDRESS` to the address OpenRefine users will reach, because the service's links are built from it. The `arches_lingo.W001` system check warns while it is empty or a local address such as `localhost`.
- **Request limits:** each request is capped at 50 queries or ids, and each query at 25 candidates and 25 property values. On a public server, also limit request rates, at your reverse proxy or with `LINGO_RECONCILIATION_RATE_LIMIT`, which answers callers over the limit with HTTP 429. The `arches_lingo.W002` system check warns while the service is enabled with no rate limit set; if your reverse proxy limits rates instead, add it to `SILENCED_SYSTEM_CHECKS`.
- **Rate limiting setup:** the setting is enforced with [django-ratelimit](https://django-ratelimit.readthedocs.io/), the library Arches uses for its own login limits. It counts requests per client address in `RATELIMIT_USE_CACHE` (the default cache), which must be shared by every server process (such as Redis or Memcached, not the per-process default). Behind a reverse proxy, set `RATELIMIT_IP_META_KEY` to the header carrying the client address; otherwise every caller shares one limit.
- **Counting clients:** OpenRefine sends reconciliation and data extension batches from the OpenRefine server, so all users of a shared OpenRefine instance count as one client. Suggest and preview requests come from each user's browser, and OpenRefine loads a preview for each candidate a user hovers over, so leave room for those when choosing a rate.

### Reconciliation worksheets and match link import

Editors can also match Lingo concepts to external authorities with OpenRefine. This needs no setting, and is separate from the reconciliation service above:
- **Worksheet:** the Export dialog of a scheme, a concept set or advanced search results offers a reconciliation worksheet to editors, a CSV with one row per non-retired concept (at most 10,000; `LINGO_RECONCILIATION_WORKSHEET_MAX_CONCEPTS`). A value that begins with `=`, `+`, `@`, a tab or a carriage return is written with a leading apostrophe so that a spreadsheet does not run it as a formula; remove the apostrophe in OpenRefine before reconciling that column.
- **Import:** "Import Match Links" on a scheme or on the concept matching page takes the worksheet back once its `match_uri` column is filled in (and optionally `match_type`: `exactMatch`, `closeMatch` or `relatedMatch`). Any CSV with `concept_id` and `match_uri` columns works. The file is previewed first, and the import only adds links, to concepts the editor may edit.
- **Workers:** with a Celery worker the import runs in the background and the editor is notified when it finishes. Without one it runs within the request and is limited to 500 links (`LINGO_MATCH_LINK_IMPORT_MAX_LINKS_WITHOUT_WORKER`).
- **Records:** each upload is kept as a match link import, listed read-only in the Django admin with its file name, user, outcome counts and the edit log transaction that groups what it wrote. An upload that was previewed but never applied is discarded when the same user uploads again.

### Settings reference

| Setting | Default | Purpose |
|---|---|---|
| `LINGO_ALLOW_ANONYMOUS_ACCESS` | `False` | Let users browse Lingo read-only without signing in |
| `LINGO_ALLOW_ANONYMOUS_EXPORT` | `False` | Let anonymous users export; needs `LINGO_ALLOW_ANONYMOUS_ACCESS` |
| `LINGO_IMPORT_CELERY_BYTE_SIZE_LIMIT` | `1_000_000` | Size in bytes above which a SKOS import needs a Celery worker |
| `LINGO_CELERY_CONCEPT_COUNT_THRESHOLD` | `1000` | Concept count above which an export, an RDM migration or a scheme lifecycle change needs a Celery worker |
| `LINGO_MATCH_TASK_QUEUE` | `None` | Celery queue for match searches; the default queue when unset |
| `LINGO_MATCH_PARALLEL_WORKERS` | `8` | PostgreSQL parallel workers for similar-label matching |
| `LINGO_MATCH_WORK_MEM` | `"64MB"` | PostgreSQL `work_mem` for similar-label matching |
| `LINGO_MATCH_SLICE_COUNT` | `16` | Slices a match search is split into; more slices report progress more often |
| `LINGO_MATCH_STALE_SECONDS` | `300` | Seconds without progress after which a match search is treated as lost |
| `LINGO_RECONCILIATION_ENABLED` | `False` | Turn on the OpenRefine reconciliation service |
| `LINGO_RECONCILIATION_SERVICE_NAME` | `"Arches Lingo"` | Service name shown in OpenRefine |
| `LINGO_RECONCILIATION_RATE_LIMIT` | `None` | Requests per client address, such as `"120/m"` |
| `LINGO_RECONCILIATION_WORKSHEET_MAX_CONCEPTS` | `10000` | Most concepts in a reconciliation worksheet |
| `LINGO_MATCH_LINK_IMPORT_MAX_LINKS_WITHOUT_WORKER` | `500` | Most links in a match link import run without a Celery worker |
| `LINGO_MATCH_LINK_IMPORT_STALE_SECONDS` | `1800` | Seconds without progress after which a running match link import is treated as lost |
| `LINGO_MATCH_LINK_IMPORT_STALE_PENDING_SECONDS` | `21600` | Seconds a match link import may wait for a worker before it is treated as lost |


## Translating Lingo

Lingo's interface ships in English. A project can add its own translations, and reviewed translations contributed back to Lingo can then be used by every project.

Lingo has two translation templates in `arches_lingo/locale/`:
- `messages.pot`: the interface text shown in the browser.
- `django.pot`: messages from the server, such as import, export and validation errors.

Translation tools such as [Poedit](https://poedit.net/) and [Weblate](https://weblate.org/) create, update and check catalogs from these templates. The commands below use [GNU gettext](https://www.gnu.org/software/gettext/) (`msginit`, `msgmerge`, `msgattrib`, `msgcat` and `msgfmt`). Replace `my_project_name` with your project's package name and `ar` with your language code.

### Adding a language to your project

1. Add the language to `LANGUAGES` in your project's settings, such as `("ar", "Arabic")`. Arches lays out right-to-left languages, such as Arabic and Hebrew, right to left.

2. From your project's top-level directory (the one with `package.json`), find Lingo's templates and create a catalog from each:

    ```
    LINGO_LOCALE=$(python -c "import arches_lingo, os; print(os.path.join(os.path.dirname(arches_lingo.__file__), 'locale'))")
    mkdir -p my_project_name/locale/ar/LC_MESSAGES
    msginit --no-translator --locale=ar --input="$LINGO_LOCALE/messages.pot" --output-file=my_project_name/locale/ar/app.po
    msginit --no-translator --locale=ar --input="$LINGO_LOCALE/django.pot" --output-file=my_project_name/locale/ar/LC_MESSAGES/django.po
    ```

    Check that each catalog's `Plural-Forms` header is set for your language. `msginit` doesn't always fill it in, and `msgfmt` rejects the placeholder.

3. Translate the catalogs. Untranslated strings stay in English, so a partial translation works.

4. Compile them. For the interface, add the language to `locales` in your project's `gettext.config.js` and run `npm run gettext:compile`, which writes `my_project_name/locale/ar.json`. For server messages:

    ```
    msgfmt --check --output-file=my_project_name/locale/ar/LC_MESSAGES/django.mo my_project_name/locale/ar/LC_MESSAGES/django.po
    ```

    Restart the server. Arches reads both from your project's `locale` folder. If Lingo also ships a translation for the language, your project's translation is used for any string it translates.

When you upgrade Lingo, merge the new templates into your catalogs, translate anything new or marked fuzzy, and compile again:

```
msgmerge --update --backup=none my_project_name/locale/ar/app.po "$LINGO_LOCALE/messages.pot"
msgmerge --update --backup=none my_project_name/locale/ar/LC_MESSAGES/django.po "$LINGO_LOCALE/django.pot"
```

**If your project translates its own text too:** `npm run gettext:extract` and `python manage.py makemessages` rebuild your catalogs from your project's source code alone, so they set Lingo's strings aside as obsolete. Keep Lingo's translations in catalogs of their own, such as `my_project_name/locale/ar/arches_lingo.po`, and combine them with yours before compiling. For the interface:

```
npm run gettext:extract
msgattrib --no-obsolete --output-file=my_project_name/locale/ar/app.po my_project_name/locale/ar/app.po
msgcat --use-first --output-file=my_project_name/locale/ar/app.po my_project_name/locale/ar/app.po my_project_name/locale/ar/arches_lingo.po
npm run gettext:compile
```

Server messages work the same way, with `django.po` in place of `app.po`. Where both catalogs translate the same string, `--use-first` keeps your project's translation.

**Labels from reference data:** some labels, such as label and note types and the language names in label and note lists, come from Lingo's controlled lists rather than these catalogs. Add labels in your language to those list items in the Controlled List Manager, and Lingo shows them to users who choose that language.

### Contributing a translation to Lingo

1. Set up Lingo for development (see [Developer Setup](#developer-setup-for-contributing-to-the-arches-lingo-project)) and cut a branch as described in [Committing changes](#committing-changes).

2. Create the catalogs from the templates:

    ```
    mkdir -p arches_lingo/locale/ar/LC_MESSAGES
    msginit --no-translator --locale=ar --input=arches_lingo/locale/messages.pot --output-file=arches_lingo/locale/ar/app.po
    msginit --no-translator --locale=ar --input=arches_lingo/locale/django.pot --output-file=arches_lingo/locale/ar/LC_MESSAGES/django.po
    ```

    If you already translated Lingo in your project, copy those catalogs instead.

3. Have a fluent speaker review the translation, and say who reviewed it in your pull request.

4. Add the language to `locales` in `gettext.config.js`, then compile both catalogs:

    ```
    npm run gettext:compile
    msgfmt --check --output-file=arches_lingo/locale/ar/LC_MESSAGES/django.mo arches_lingo/locale/ar/LC_MESSAGES/django.po
    ```

5. Commit `app.po`, `ar.json`, `django.po` and `django.mo`, and open a pull request. Once a language is listed in `gettext.config.js`, `npm run gettext:extract` keeps its catalog in step with the template.


## Loading Data

-   **SKOS files:** Lingo Editors import RDF/XML (`.xml`, `.rdf`), Turtle (`.ttl`) or N-Triples (`.nt`) files with "Import Thesauri" on the Schemes page. A subject matches an existing scheme or concept through `owl:sameAs` (which Lingo's own export writes), the legacy id an earlier import recorded, or one of the resource's URIs. Matched resources are either overwritten or ignored:
    - **Overwrite** replaces labels, notes, matches and relationships. Values the file repeats unchanged keep their sources, contributors and dates; changed or removed values are replaced without them. It refuses the whole import if any matched resource is Published or Locked. Retired concepts are left as they are and the rest of the file still loads.
    - **Ignore** adds the resources that don't match. Matched resources keep everything they have, and gain only the relationships in the file that they lack, unless they are Published, Locked or Retired.
    - An associative relationship (`skos:related` or a typed Getty relationship) is saved on both concepts, as it is when made in the interface. One whose Getty type is not in the related properties list is saved without a type.
    - A concept's own export describes that concept as a scheme, so importing it is refused under either option. To update a branch, export and import its scheme.
    - An import can be undone from the Bulk Data Manager, which restores the values an Overwrite replaced, except for loads run with `--bypass-staging`.
    - To update resources imported through the interface before Lingo 1.2, which recorded no legacy id, export them from Lingo, edit the export and import it with Overwrite.

    From the command line:
    ```
    python manage.py packages -o import_lingo_resources -s path/to/file.xml -ow overwrite
    ```
    Run `python manage.py packages --help` for the other import options.
-   **Getty AAT:** `python manage.py load_aat` downloads the Art & Architecture Thesaurus and loads it as a locked scheme [1]. Run it with `--help` for options.
-   **Fixtures:** `dump_lingo_fixtures` and `load_lingo_fixtures` copy Lingo data, with the languages it uses, between installations.


## Developer Setup (for contributing to the Arches Lingo project)

1. Download the arches-lingo repo:

    a.  If using the [Github CLI](https://cli.github.com/): `gh repo clone archesproject/arches-lingo`

    b.  If not using the Github CLI: `git clone https://github.com/archesproject/arches-lingo.git`

2. Download the arches package and check out the Arches 8.2 branch:

    a.  If using the [Github CLI](https://cli.github.com/): `gh repo clone archesproject/arches`

    b.  If not using the Github CLI: `git clone https://github.com/archesproject/arches.git`

    ```
    git -C arches checkout dev/8.2.x
    ```

3. Create a virtual environment outside of both repositories:
    ```
    python3 -m venv ENV
    ```

4. Activate the virtual environment in your terminal:
    ```
    source ENV/bin/activate
    ```

5. Navigate to the `arches-lingo` directory, and install the project (with development dependencies):
    ```
    cd arches-lingo
    pip install -e . --group dev
    ```

    Note: `--group dev` requires pip >= 25.0. If you have an older pip, upgrade first with `pip install --upgrade pip`.

6. Also install core arches for local development:
    ```
    pip install -e ../arches
    ```

7. Create a settings_local.py file with `DEBUG=True`:
    ```
    echo "DEBUG = True" > arches_lingo/settings_local.py
    ```

8. Set up the database and install the ontologies, branches and resource models from the package:
    ```
    python manage.py setup_db
    python manage.py packages -o load_package -a arches_lingo --yes -db
    ```

9. Load the test data:
    ```
    python manage.py loaddata tests/fixtures/data/FISH_Example_Thesauri.json.xz
    ```

10. (From the `arches-lingo` top-level directory) install the frontend dependencies:
    ```
    npm install
    ```

11. Generate the static asset bundle:

    a. If you're planning on editing HTML/CSS/JavaScript files, run `npm start`. This will start a development server that will automatically detect changes to static assets and rebuild the bundle. Open a new terminal window and activate the virtual environment in it for the next step.

    b. If you're not planning on editing HTML/CSS/JavaScript files, run `npm run build_development`

12. Run the Django server:
    ```
    python manage.py runserver
    ```

## Committing changes

NOTE: Changes are committed to the arches-lingo repository.

1. Navigate to the repository
    ```
    cd arches-lingo
    ```

2. Cut a new git branch from the development branch for the release you are working on, such as `dev/1.2.x`
    ```
    git checkout origin/dev/1.2.x -b my-descriptive-branch-name
    ```

3. If updating models or branches

    1. Manually export the model or branch from the project

    2. Manually move the exported model or branch into one of the subdirectories in the `arches-lingo/arches_lingo/pkg/graphs` directory.

4. If you added or changed text that users see, update the translation templates and commit them with your change. `npm run gettext:extract` updates the interface template, `arches_lingo/locale/messages.pot`. To update the server template, `arches_lingo/locale/django.pot`, run this from `arches_lingo/` with the virtual environment active and GNU gettext installed:
    ```
    python ../manage.py makemessages --locale en --keep-pot --extension py,htm,txt --ignore src --ignore media
    ```
    Commit only `django.pot`. The command also writes `locale/en/LC_MESSAGES/django.po`, which you can delete. CI fails if either template is out of date.

5. Add your changes to the current git commit
    ```
    git status
    git add -- path/to/file path/to/second/file
    git commit -m "Descriptive commit message"
    ```

6. Update the remote repository with your commits:
    ```
    git push origin HEAD
    ```

7. Navigate to https://github.com/archesproject/arches-lingo/pulls to open a pull request against the development branch.


## References
- [1] Contains information from the J. Paul Getty Trust, Getty Research Institute, the Art & Architecture Thesaurus, which is made available under the ODC Attribution License.
