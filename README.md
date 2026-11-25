# Welcome to Arches Lingo!

Arches Lingo is an Arches application designed to support the creation of thesaurus/vocabulary data.  It supports the creation of polyhierarchical thesauri, and provides a user interface for managing thesauri and their terms. Arches Lingo is built on top of the Arches platform, which is an open-source software platform for managing cultural heritage data.

Please see the [project page](http://archesproject.org/) for more information on the Arches project.


## Installation

If you are installing Arches Lingo for the first time, we strongly recommend that you install it as an Arches application into a existing (or new) project. Running Arches Lingo as a standalone project can provide some convenience if you are a developer contributing to the Arches Lingo project but you risk conflicts when upgrading to the next version of Arches Lingo.

Install Arches Lingo using the following command:
```
pip install arches-lingo
```

For developer install instructions, see the [Developer Setup](#developer-setup-for-contributing-to-the-arches-lingo-project) section below.


## Project Configuration

1. If you don't already have an Arches project, you'll need to create one by following the instructions in the Arches [documentation](http://archesproject.org/documentation/).

2. When your project is ready, add "arches.extensions.querysets", "arches.extensions.vue_components", "arches.extensions.controlled_lists", "arches_lingo", and "pgtrigger" to INSTALLED_APPS **below** the name of your project:
    ```
    INSTALLED_APPS = (
        ...
        "my_project_name",
        "arches.extensions.querysets",
        "arches.extensions.vue_components",
        "arches.extensions.controlled_lists",
        "arches_lingo",
    )
    ```

3. Make sure the following settings are added to your project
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

    Note: the `should_update_asynchronously: True` setting requires Celery to be running. See the [Arches documentation](http://archesproject.org/documentation/) for instructions on configuring and running Celery.

    Finding matching concepts also requires Celery: every match search runs on a worker. A search over a whole vocabulary can occupy a worker for tens of minutes, so on a production server consider giving it a queue of its own, so that imports and exports are not held up behind it:
    ```
    LINGO_MATCH_TASK_QUEUE = "lingo_matching"
    ```
    and start a worker for that queue alongside your usual one, e.g. `celery -A <project> worker -Q lingo_matching`. Left unset, match searches use the default queue. Without a worker, a search can still be run from the command line with `python manage.py detect_concept_matches`.

    Large thesaurus imports and exports also run on a worker, and are refused when none is running. Smaller ones run inside the web request. Where the line falls is set by:
    ```
    LINGO_IMPORT_CELERY_BYTE_SIZE_LIMIT = 1_000_000  # bytes of uploaded SKOS file; the default
    LINGO_CELERY_CONCEPT_COUNT_THRESHOLD = 1000  # concepts migrated from the RDM or exported; the default
    ```
    An import runs at roughly 60 KB of SKOS (about 80 concepts) a second, so keep these within the time your web server allows a request to take.

4. Optionally, enable anonymous (read-only) access by adding the following setting to your project's `settings.py` or `settings_local.py`:
    ```
    LINGO_ALLOW_ANONYMOUS_ACCESS = True
    ```
    When enabled, unauthenticated users can browse schemes, concepts, and search results in a read-only mode. When disabled (the default), all users must log in to access any Lingo content. Authenticated users who are not members of the "Lingo Editor" group will still see a read-only experience regardless of this setting.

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

    Editors can also match Lingo concepts to external authorities with OpenRefine. This needs no setting, and is separate from the reconciliation service above:
    - **Worksheet:** a scheme's Export dialog, a concept set and advanced search results each offer a reconciliation worksheet, a CSV with one row per non-retired concept (at most 10,000; `LINGO_RECONCILIATION_WORKSHEET_MAX_CONCEPTS`). A value that begins with `=`, `+`, `@`, a tab or a carriage return is written with a leading apostrophe so that a spreadsheet does not run it as a formula; remove the apostrophe in OpenRefine before reconciling that column.
    - **Import:** "Import Match Links" on a scheme or on the concept matching page takes the worksheet back once its `match_uri` column is filled in (and optionally `match_type`: `exactMatch`, `closeMatch` or `relatedMatch`). Any CSV with `concept_id` and `match_uri` columns works. The file is previewed first, and the import only adds links, to concepts the editor may edit.
    - **Workers:** with a Celery worker the import runs in the background and the editor is notified when it finishes. Without one it runs within the request and is limited to 500 links (`LINGO_MATCH_LINK_IMPORT_MAX_LINKS_WITHOUT_WORKER`).
    - **Records:** each upload is kept as a match link import, listed read-only in the Django admin with its file name, user, outcome counts and the edit log transaction that groups what it wrote. An upload that was previewed but never applied is discarded when the same user uploads again.

5. Next ensure arches and arches_lingo are included as dependencies in package.json
    ```
    "dependencies": {
        "arches": "archesproject/arches#dev/8.2.x",
        "arches_lingo": "archesproject/arches-lingo#main"
    }
    ```

6. Update urls.py to include the arches_lingo urls
    ```
    urlpatterns = [
        path("", include("arches_lingo.urls")),
    ] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    ```

7. Configure language support

    Arches Lingo uses cookie-based language switching (via Django's `django_language` cookie) rather than URL-based language prefixes. If you are running Lingo as a standalone project, ensure the following are set in your project settings:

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

    If you are using the language switcher, you will want to remove the following lines from near the bottom of your urls.py file as they will break language switching in Lingo:

    ```python
    if settings.SHOW_LANGUAGE_SWITCH is True:
        urlpatterns = i18n_patterns(*urlpatterns)
    ```

8. Install the arches application package (models and other data)
    ```
    python manage.py packages -o load_package -a arches_lingo --yes
    ```

9. Install and build front-end dependencies. Navigate to your project's app directory (the one with package.json) and run:
    ```
    npm install
    npm run build_development
    ```

10. Start your project:
    ```
    python manage.py runserver
    ```

## Developer Setup (for contributing to the Arches Lingo project)

1. Download the arches-lingo repo:

    a.  If using the [Github CLI](https://cli.github.com/): `gh repo clone archesproject/arches-lingo`
    
    b.  If not using the Github CLI: `git clone https://github.com/archesproject/arches-lingo.git`

2. Download the arches package:

    a.  If using the [Github CLI](https://cli.github.com/): `gh repo clone archesproject/arches`

    b.  If not using the Github CLI: `git clone https://github.com/archesproject/arches.git`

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

8. Run the Django server:
    ```
    python manage.py runserver
    ```

9.  (From the `arches-lingo` top-level directory) install the frontend dependencies:
    ```
    npm install
    ```

10. Once the dependencies have been installed, generate the static asset bundle:

    a. If you're planning on editing HTML/CSS/JavaScript files, run `npm start`. This will start a development server that will automatically detect changes to static assets and rebuild the bundle.

    b. If you're not planning on editing HTML/CSS/JavaScript files, run `npm run build_development`

11. If you ran `npm start` in the previous step, you will need to open a new terminal window and activate the virtual environment in the new terminal window. If you ran `npm run build_development` then you can skip this step.

12. Install the ontologies, branches, and resource models from the package.
    ```
    python manage.py setup_db
    python manage.py packages -o load_package -a arches_lingo --yes -db
    ```

13. Load the test data:
    ```
    python manage.py loaddata tests/fixtures/data/FISH_Example_Thesauri.json.xz
    ```

14. In the terminal window that is running the Django server, halt the server and restart it.
    ```
    (ctrl+c to halt the server)
    python manage.py runserver
    ```

## Committing changes

NOTE: Changes are committed to the arches-lingo repository. 

1. Navigate to the repository
    ```
    cd arches-lingo
    ```

2. Cut a new git branch
    ```
    git checkout origin/main -b my-descriptive-branch-name
    ```

3. If updating models or branches

    1. Manually export the model or branch from the project

    2. Manually move the exported model or branch into one of the subdirectories in the `arches-lingo/arches_lingo/pkg/graphs` directory.

4. Add your changes to the current git commit
    ```
    git status
    git add -- path/to/file path/to/second/file
    git commit -m "Descriptive commit message"
    ```

5. Update the remote repository with your commits:
    ```
    git push origin HEAD
    ```

6. Navigate to https://github.com/archesproject/arches-lingo/pulls to see and commit the pull request


## References
- [1] Contains information from the J. Paul Getty Trust, Getty Research Institute, the Art & Architecture Thesaurus, which is made available under the ODC Attribution License.
