# sqlite-backup-keeper

Copy a live SQLite database without stopping the app, check the copy, and keep only the newest backups.

## Quick start

Run a backup against a local database:

```sh
python -m src.sqlitebackup app.db --out backups/ --keep 5 --json
```

A successful run prints a JSON summary like this:

```json
{
  "bytes": 24576,
  "integrity": "ok",
  "removed": [],
  "snapshot": "backups/app-20250614T091500Z.db",
  "source": "app.db"
}
```

The source file is opened read-only. The copy is made with SQLite's backup API, then `PRAGMA integrity_check` runs against the new snapshot before it is reported as valid.

## How it works

1. The CLI checks that `--keep` is at least one.
2. The source database is opened in read-only mode.
3. SQLite copies pages into a new file under `--out`.
4. The new file is opened and checked with `PRAGMA integrity_check`.
5. Older files for the same source are removed until `--keep` snapshots remain.

Snapshot names include a UTC timestamp, so they sort in creation order. If two backups land in the same second, a numeric suffix keeps the names unique.

## Options

| Flag | Default | Purpose |
| --- | --- | --- |
| `database` | required | Path to the SQLite file to copy |
| `--out` | `backups` | Directory where snapshots are written |
| `--keep` | `5` | Number of snapshots to retain |
| `--json` | off | Print a machine-readable summary |

Exit codes are simple: `0` for success, `1` for a missing source or backup error, and `2` for an invalid `--keep` value.

## Output layout

```text
backups/
  app-20250613T180000Z.db
  app-20250614T091500Z.db
  app-20250615T120000Z.db
```

Retention only removes files that match the source name and snapshot suffix. Other files in the backup directory are left alone.

## Development and tests

```sh
git clone https://github.com/bitu6/sqlite-backup-keeper.git
cd sqlite-backup-keeper
python -m unittest discover -s tests -v
```

The project uses only the Python standard library. The main module lives in `src/sqlitebackup.py`, and the tests use temporary directories so they do not touch real databases.

## Limitations

- The backup API copies a consistent database view, but very large databases still need temporary disk space for the new file.
- Retention is based on file names, not on a manifest database.
- The tool does not schedule itself; pair it with cron, systemd timers, or another scheduler.
