# Repository conventions

- Keep the artist apps and inventory business logic independent within the existing Django project.
- Preserve artist URL paths and reverse names. Use the `painted_tips` namespace for the inventory and showcase.
- Use Django’s default user model. Reference it through `settings.AUTH_USER_MODEL` in models and use `get_user_model()` in application code.
- Scope private inventory reads and writes by owner. Keep ownership out of writable forms. Require POST and CSRF protection for state changes.
- Publish through an explicit visibility flag and a public field allowlist. Keep protected inventory uploads outside public media and static storage. All inventory image delivery goes through permission-checked views.
- Extend the brand layouts from the shared base. Keep shared tokens and generic navigation logic under `static/` and application styles in their respective apps.
- Rehearse migrations and data imports on isolated databases. Keep the Painted Tips source repository read-only and use explicit owner mapping for source records.
