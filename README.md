# Lane’s Lane and Painted Tips

Lane’s Lane is the artist portfolio at `/`. Painted Tips is the public nail polish showcase and signed-in collection inventory at `/painted-tips/`. Both use the same Django project, database, authentication and deployment.

## Local development

Use Python 3.12 and the pinned dependencies.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Run `createsuperuser` only when you need a local admin account. Use `/admin/` to manage portfolio content and provision users. Sign in to Painted Tips separately through its navigation or follow the sign-in prompt from inventory. The same Django session applies to both sections.

`MainPage`, `gallery` and `contact` own the portfolio. The `inventory` app owns polish records, private owner workflows and public publication. Painted Tips URLs use the `painted_tips` namespace. The brands extend their own layouts from `templates/base.html` and use shared assets under `static/`.

Inventory items start private. Only the owner can manage them, and only explicitly published fields and images appear in the public collection. Inventory uploads live under `inventory-media/` and are delivered through access-checked Django views. Keep that directory outside any web-server alias or static root.

## Import a Painted Tips inventory

Use a consistent snapshot of the source SQLite database and an isolated copy of the destination for rehearsal. Review the source-owner to destination-account mapping before import. Use the same dataset identifier for subsequent runs of the same source.

```sh
python manage.py import_painted_tips /path/to/source.sqlite3 \
  --dataset painted-tips-local --owner-map 42=17
```

The example maps source user 42 to destination user 17. Repeat `--owner-map` for each source owner. The default is a dry run. After reviewing the counts, add `--commit` to write to the selected destination database. Imported items start private. The import ledger prevents duplicate inserts and preserves edits and deletions in the destination when the same snapshot is rerun. Changed source rows or owner mappings require review before the import can proceed. Source accounts, credentials and permissions stay in the source.

## Verification

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

The tests use an isolated database. For production configuration and backup instructions, see [the deployment guide](deploy/README.md). For the original architectural decisions and phased plan, see [the integration plan](docs/integration-plan.md).
