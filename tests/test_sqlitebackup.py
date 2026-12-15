import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.sqlitebackup import (
    BackupError,
    backup_database,
    main,
    prune_snapshots,
    verify_database,
)


def make_database(path: Path) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.execute('CREATE TABLE notes (id INTEGER PRIMARY KEY, body TEXT)')
        connection.execute('INSERT INTO notes (body) VALUES (?)', ('hello',))
        connection.commit()
    finally:
        connection.close()


class BackupTests(unittest.TestCase):
    def test_backup_creates_verified_copy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'app.db'
            make_database(source)
            summary = backup_database(source, root / 'backups', keep=2)
            snapshot = Path(summary['snapshot'])
            self.assertTrue(snapshot.exists())
            self.assertEqual(summary['integrity'], 'ok')
            self.assertEqual(verify_database(snapshot), 'ok')
            connection = sqlite3.connect(snapshot)
            try:
                row = connection.execute('SELECT body FROM notes').fetchone()
            finally:
                connection.close()
            self.assertEqual(row[0], 'hello')

    def test_retention_keeps_newest_snapshots(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'app.db'
            make_database(source)
            out = root / 'backups'
            start = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
            for offset in range(3):
                backup_database(source, out, keep=2, moment=start + timedelta(days=offset))
            snapshots = sorted(out.glob('app-*.db'))
            self.assertEqual(len(snapshots), 2)
            self.assertIn('20250102', snapshots[0].name)
            self.assertIn('20250103', snapshots[1].name)

    def test_keep_guard_rejects_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'app.db'
            make_database(source)
            with self.assertRaises(ValueError):
                backup_database(source, root / 'backups', keep=0)
            with self.assertRaises(ValueError):
                prune_snapshots(root, source, keep=0)

    def test_missing_source_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(BackupError):
                backup_database(root / 'missing.db', root / 'backups', keep=2)

    def test_cli_prints_json_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'app.db'
            make_database(source)
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                code = main([str(source), '--out', str(root / 'backups'), '--keep', '2', '--json'])
            self.assertEqual(code, 0)
            payload = json.loads(buffer.getvalue())
            self.assertEqual(payload['integrity'], 'ok')
            self.assertTrue(Path(payload['snapshot']).exists())

    def test_cli_rejects_zero_keep(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'app.db'
            make_database(source)
            code = main([str(source), '--out', str(root / 'backups'), '--keep', '0'])
            self.assertEqual(code, 2)
