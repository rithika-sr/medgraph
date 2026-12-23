"""The web app's static snapshot matches what the API code returns today.

Regenerate it after any data or API change with:
    uv run python -m medgraph.snapshot
"""

from medgraph.snapshot import DEFAULT_OUT, build_snapshot, render, to_sqlite


def test_to_sqlite_dequalifies_tables_and_rewrites_ilike():
    sql = "SELECT name FROM MEDGRAPH_DB.CORE.PARTS WHERE name ILIKE ? ESCAPE '!'"
    assert to_sqlite(sql) == "SELECT name FROM PARTS WHERE name LIKE ? ESCAPE '!'"


def test_committed_snapshot_is_up_to_date():
    files = build_snapshot()
    stale = [rel for rel, data in files.items()
             if not (DEFAULT_OUT / rel).is_file() or (DEFAULT_OUT / rel).read_text(encoding="utf-8") != render(data)]
    assert not stale, f"web/public/snapshot is stale ({len(stale)} files); run: uv run python -m medgraph.snapshot"


def test_snapshot_has_no_extra_generated_files():
    expected = set(build_snapshot())
    on_disk = {p.relative_to(DEFAULT_OUT).as_posix() for p in DEFAULT_OUT.rglob("*.json")}
    extra = on_disk - expected - {"agent-examples.json"}
    assert not extra, f"unexpected snapshot files: {sorted(extra)[:5]}"
