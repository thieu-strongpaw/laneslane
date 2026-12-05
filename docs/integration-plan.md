# Lane’s Lane and Painted Tips integration plan

Phase 1 review for approval. Lane’s Lane is the destination at `/home/thieu/Lanes/Jacki`, on the clean starting branch `feature/nail-polish-tracker` at `c799a50`. Painted Tips is the read-only reference at `/home/thieu/painted_tips`, on `main` at `3e1b44b`. This plan records local findings. Production contents and live configuration require separate verification.

## Repository comparison

Lane’s Lane has eleven visible commits from `e9bad26`, with an artist-site beta at `cee31dd` and deployment scaffolding at `c799a50`. Painted Tips has two visible commits from `4959ab9`, with the second establishing the Django app structure. Import selected inventory files in a reviewable commit recording source commit and paths. Merging unrelated histories would bring in a second project configuration, duplicated account flows, and development settings with hardcoded secrets. Git provenance remains available in the reference repo.

Both local environments report Python 3.12.3. Lane’s Lane reports Django 6.1.2 and pins Django, asgiref, Pillow and sqlparse in `requirements.txt`. Painted Tips reports Django 5.0.14 and has no tracked dependency manifest. Both use SQLite, Django templates, and standard Django middleware. Lane’s Lane has an Apache deployment guide and an empty `notes` file. Painted Tips has a `database_notes` design sketch whose marketplace concepts exceed the implemented schema. No in-repository `AGENTS.md` or root README was found in either checkout.

| Component | Source | Existing functionality and dependencies | Proposed action and rationale | Integration risks |
| --- | --- | --- | --- | --- |
| Artist homepage | Lane’s Lane `MainPage` | Profile, hero and public spotlights from Django ORM, templates and uploaded images | KEEP behavior, models, admin, migrations and URL names | Hero and responsive cascade can shift when extracting the layout |
| Gallery | Lane’s Lane `gallery` | Albums and public artwork listing, with artwork administration, Pillow and media | KEEP | Public Apache aliases can expose a known file URL independently of the gallery queryset |
| Contact | Lane’s Lane `contact` | Admin-editable contact record and display-only page with empty state | KEEP | Preserve escaping and absent-record rendering |
| Admin and authentication | Lane’s Lane Django auth and admin | Default user, session middleware and styled artist studio | KEEP user model and admin URLs. CONSOLIDATE Painted Tips login and logout with Django auth | ID collisions, privilege propagation and unintended redirect targets |
| Accounts | Painted Tips `accounts` | CustomUser adds bio and profile picture. Registration, login and profile scaffolding use custom forms and templates | DEFER custom model, registration and profile UI. Add a separate profile only for a confirmed data or product requirement | Swapping user models would change existing migration and foreign-key dependencies |
| Inventory | Painted Tips `inventory` | `PolishItem`, swappable owner FK, admin registration and authenticated owner-scoped list/create. Starter form and incomplete templates | IMPORT model, initial migration and useful view patterns. REFACTOR forms, templates, admin permissions and CRUD | Trusting submitted owner IDs, accidental disclosure and Django 5-to-6 compatibility |
| Showcase and branded landing | Missing | Existing marketplace display provides a rough content reference | Implement within inventory under the Painted Tips brand using explicit publication | Public templates must receive only approved display fields |
| Marketplace | Painted Tips `marketplace` | List/detail queries over `is_for_sale`; no marketplace model or migration. Detail exposes notes and owner username | DEFER app, routes and templates. Retain the legacy sale flag internally where needed for transfer | Sale intent could accidentally be treated as visibility |
| Shared frontend | Lane’s Lane root templates and static files, Painted Tips prototype templates | Lane’s Lane base owns hero, sticky navigation, content and footer. Source base is skeletal, inventory list stands alone and account templates have markup defects | CONSOLIDATE the base and shared CSS tokens. REFACTOR each brand into its own layout. RETIRE the unreferenced duplicate homepage JavaScript after reference and behavior checks | Changed cascade, sticky positioning or keyboard behavior |
| Deployment and dependencies | Lane’s Lane `laneslane` and `deploy` | Environment-based production settings, Apache/mod_wsgi, Cloudflare Tunnel, SQLite, static collection and separate deployment storage | KEEP the topology and dependency baseline. REFACTOR media handling for protected inventory images | Public media alias, edge caching, Apache Python ABI and filesystem permissions |
| Tests | Lane’s Lane `contact/tests.py` and `laneslane/tests.py`; app test scaffolding in both projects | Seven working baseline tests cover contact, routing, gallery visibility and production entrypoint/settings. Painted Tips app tests are placeholders | KEEP existing tests and extend coverage for integration and privacy | Current gallery coverage checks listing, while direct file delivery requires its own tests |

## Architecture and routing

Use one Django project, one SQLite database, one session and authentication system, and the existing deployment. Keep the artist apps independent of inventory. Shared navigation uses named URLs, and shared UI files contain presentation only. A single inventory app can own both public and private views because they use the same records and publication policy. A separate showcase app or copied showcase table would add coordination and publication state to synchronize.

```text
laneslane/                  project settings and root routes
MainPage/ gallery/ contact/ existing artist applications
inventory/                  models, migrations, forms, scoped views and tests
  templates/inventory/     Painted Tips pages
  static/inventory/        Painted Tips-specific styles
templates/
  base.html                 HTML shell, shared assets and layout blocks
  artist/base.html          artist branding, home hero slot and navigation
  painted_tips/base.html    Painted Tips branding and navigation
  admin/                    existing studio customization
static/css/base.css        shared tokens and components
static/js/base.js          shared navigation behavior
deploy/                    existing release configuration
```

Preserve `/` (`home`), `/gallery/` (`gallery`), `/contact/` (`contact`), the permanent `/MainPage/` redirect and `/admin/`. Mount the inventory URLconf at `/painted-tips/` with the `painted_tips` namespace.

| Proposed route under `/painted-tips/` | Access |
| --- | --- |
| `/`, `/collection/`, `/collection/<pk>/` | Public landing and explicitly published list/detail |
| `/inventory/`, `/inventory/add/`, `/inventory/<pk>/`, `/inventory/<pk>/edit/`, `/inventory/<pk>/delete/` | Signed-in owner workflows. Delete GET displays confirmation, POST changes data |
| `/inventory/<pk>/publish/`, `/inventory/<pk>/unpublish/` | Owner-scoped POST with CSRF |
| `/login/`, `/logout/` | Django login and POST logout with explicit local redirect targets |
| Public collection and private inventory image routes | Separate view checks for publication and ownership, respectively |

Add a visually distinct same-tab link in artist navigation and an obvious same-tab return link in Painted Tips. Keep system typography, peach sticky nav, cream backgrounds, rust accents, visible focus and the current spacing. Preserve the homepage hero before the sticky nav and existing body-child positioning. Compare the current 768px nav and 640px gallery behavior before and after extraction. Move genuine shared colors, spacing, buttons, cards and form controls into custom properties and shared component rules. Keep artwork presentation and inventory specifics in their apps. Guard shared menu JavaScript for missing elements and verify keyboard interaction and `aria-expanded`.

## Authentication, records and transfer

Keep `auth.User`. Django’s existing IDs, password identities, groups and migration graph stay in place. `PolishItem.owner` continues to use `settings.AUTH_USER_MODEL` with the existing cascading deletion relationship. Confirm account-deletion and inventory retention expectations before offering any account deletion beyond the existing administrative capabilities. A one-to-one profile can carry bio or image later if needed. Changing `AUTH_USER_MODEL` would require explicit approval and a separate plan for rebuilding affected foreign keys, migration dependencies, permissions and content types.

Keep brand, name, optional color, condition, private notes and creation timestamp. Keep the historical sale flag private. Add opt-in visibility defaulting to false, optional public description, optional protected swatch image and a modification timestamp. For imported rows preserve the source creation time and document how the new modification time is initialized. Defer finish and quantity until a taxonomy or multiple-bottle workflow justifies them. The publication queryset and presentation fields should explicitly permit only public metadata, with the public image URL derived from the published record. Keep private notes, condition, owner identity and sale status out of public context. Search and filter the authenticated owner’s queryset by brand, name, color and publication state.

Assign owner server-side on creation. Scope every read and mutation by owner before looking up the record, return 404 for other owners’ objects, and keep the owner field out of writable forms. Keep staff access to inventory explicit through reviewed admin permissions or omit inventory admin mutations from the initial import. Validate uploaded images by content, dimensions and size. Stage replacements and clean up obsolete files after commit, with reporting for cleanup failures. Store inventory images outside public aliases in development and production. Serve them through permission-checked views, apply cache controls and verify tunnel rules so an unpublished item’s image cannot remain available from a shared cache. Existing gallery media behavior is a separate audit item.

The read-only local copies both pass SQLite integrity checks and have zero foreign-key violations. Lane’s Lane contains one user, one artist profile, two spotlights, one album, two gallery images and zero contact records. All five referenced artist/gallery images exist. Its app migrations are `MainPage.0001/0002`, `gallery.0001` and `contact.0001`. Painted Tips has two custom users, three polishes with one distinct owner, one legacy sale flag set and zero populated profile pictures. Its app migrations are `accounts.0001` and `inventory.0001`. Local counts establish a transfer candidate, and production inventory must be verified separately.

1. Inspect the target migration graph and take consistent database and media snapshots. Use filesystem-isolated copies for rehearsals. Confirm the authoritative Painted Tips snapshot and approve a source-ID to destination-user map. Never infer ownership from a shared integer ID or email address. Preserve existing destination accounts. Provision any approved missing account explicitly, with no inherited staff/superuser privileges and an approved credential setup.
2. Reuse the reviewed inventory initial migration, whose swappable dependency resolves to Lane’s Lane’s default user. Add an incremental migration for showcase fields and any import bookkeeping required by the final transfer design. Keep existing migrations and applied records intact. Apply from scratch and to a Lane’s Lane snapshot. Leave source auth, sessions, groups, admin logs and migration history in the source database.
3. Build an explicit, dry-runnable import command for a read-only source snapshot. Validate schema, owner map and counts before any writes. Preserve source values and creation times. Use stable source identity plus source item ID as an import key recorded transactionally with new rows. Report duplicates, conflicts and unmapped owners without personal data. Abort on conflicts. Re-running an unchanged snapshot should create zero duplicates and preserve edits in the target. Do not copy source IDs as destination primary keys. Set imported visibility false regardless of sale state.
4. Reconcile counts per approved destination owner, field values and visibility. Validate all retained application data and media. Inventory currently has no image field. If a later snapshot has media requiring transfer, use a file manifest and validate hashes, paths and readability before activation.

## Implementation and release sequence

1. Phase 2 establishes auth ownership, the inventory migration graph and a transfer rehearsal. Suggested commit `Plan and validate inventory data transfer`.
2. Phase 3 extracts the base and shared styles and verifies artist regressions. Suggested commit `Extract shared layouts and preserve artist styling`.
3. Phase 4 adds Painted Tips landing, branded navigation and URL namespace. Suggested commit `Add the Painted Tips branded section`.
4. Phase 5 implements owner CRUD, browse and search, publication and protected media. Suggested commit `Add owner-scoped polish inventory and public collection`.
5. Phase 6 validates integrated settings, deployment and backup procedures. Suggested commit `Integrate inventory with the existing deployment`.
6. Phase 7 finishes regression verification and updates README, stable AGENTS conventions and deployment documentation. Suggested commit `Verify branded integration and document operation`.

Keep settings, URLconf, shared base and inventory migrations under one integration owner during implementation. Assign app tests, app templates and import tooling to separate owners or worktrees. Review each phase on the feature branch before release. Scope excludes marketplace transactions, carts, payments, shipping, public registration, social features and additional infrastructure.

Retain Apache/mod_wsgi on Python 3.12 with the loopback listener and Cloudflare Tunnel, environment-based production settings, and the existing static collection process. Production uses external data under `/var/lib/laneslane` and static output under `/srv/laneslane/staticfiles`. Verify the private image directory lies outside Apache aliases and the Django debug media root. Both development settings contain hardcoded keys and enable debug. Production Lane’s Lane requires an explicit secret and hosts through its environment settings. Review history exposure and rotate any key reused outside development through the deployment owner. Keep secret files, databases, uploads, virtual environments and generated static ignored. Deploy documentation describes the intended topology and was reviewed locally.

For an approved release, record the prior commit and configuration, quiesce writes, snapshot database and media together, and test restoration on isolated storage. Rehearse migrations, import, static collection and startup on copies. Smoke-test portfolio paths, login, owner access, collection and public and private image delivery before reopening writes. For code-only changes, restore the prior release and recollect its static assets. If old code cannot safely use the migrated schema, keep writes paused and restore the matching database and media snapshot after approval. If writes have resumed, preserve a snapshot of the current state and reconcile new writes before any restore.

## Baseline and verification

Lane’s Lane local execution with its existing virtual environment:

- `python manage.py check` completed with zero issues.
- `python manage.py makemigrations --check --dry-run` reported no changes.
- `python manage.py test --noinput` passed all seven tests using Django’s isolated test database.
- `python manage.py check --deploy --settings=laneslane.production` with dummy local configuration completed with the documented HSTS warnings `security.W005` and `security.W021` for subdomain and preload options.

Phase 1 did not execute the source project, run browser or Apache checks, rehearse a transfer, or query production. After approval, rerun the baseline commands and verify fresh migrations and migrations against a safe copy. Cover artist pages, empty states and redirect compatibility, both navs, static loading, login/logout and safe redirect handling, owner CRUD and filtering, CSRF, cross-owner ID and form manipulation, public defaults and unpublishing, private field exclusion and direct image requests, rejected uploads and replacement behavior. Test import dry-run, repeated execution, mismatched owners, failure rollback and preservation of target and source data. Run a desktop/mobile browser comparison with keyboard and focus checks and confirm proxy and cache behavior against a staging configuration before release.

Suggested Phase 1 commit after approval: `Document Lane’s Lane and Painted Tips integration plan`. Implementation begins only after review and approval of this plan.
