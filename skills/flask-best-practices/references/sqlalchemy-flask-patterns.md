# Flask-SQLAlchemy review patterns

- **Rollback**: any `db.session.commit()` in a `try` needs `db.session.rollback()` in `except` before returning/re-raising.
- **N+1**: loops over `user.orders` or serializers touching relationships need `selectinload` (collections) / `joinedload` (scalar) in the originating query.
- **Pagination**: `.all()` on user-facing lists; require `paginate(..., max_per_page=100)` or `limit()`.
- **Bulk work**: `add()+commit()` inside loops; prefer one commit, `session.execute(insert(...), rows)` (SQLAlchemy 2.0), or `bulk_insert_mappings`.
- **Race conditions**: read-then-write on counters/balances/uniqueness without `with_for_update()`, a unique constraint, or an atomic `UPDATE ... SET x = x + 1`. Catch `IntegrityError` instead of check-then-insert.
- **Raw SQL**: `text(f"...")` / `%` formatting; require bound parameters (`text("... :id"), {"id": v}`).
- **Session scope**: sessions or model instances kept in globals/caches or used across threads; detached-instance access after commit with `expire_on_commit=True`.
- **Migrations**: model changes without an Alembic migration; non-nullable column added with no server default on large tables.
