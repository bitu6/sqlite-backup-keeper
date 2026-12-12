'''Back up live SQLite databases with the online backup API.'''

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SNAPSHOT_SUFFIX = '.db'


class BackupError(Exception):
    '''Raised when a snapshot cannot be created or verified.'''


def utc_stamp(moment: datetime | None = None) -> str:
    '''Return a compact UTC timestamp suitable for file names.'''
    current = moment or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')


def snapshot_stem(source: Path) -> str:
    '''Build a safe file name stem from the source database name.'''
    cleaned = ''.join(
        character if character.isalnum() or character in '-_' else '-'
        for character in source.stem
    )
    return cleaned.strip('-_') or 'database'


def choose_snapshot_path(
    out_dir: Path,
    source: Path,
    moment: datetime | None = None,
) -> Path:
    '''Pick a timestamped path that does not overwrite an existing snapshot.'''
    base = f'{snapshot_stem(source)}-{utc_stamp(moment)}'
    candidate = out_dir / f'{base}{SNAPSHOT_SUFFIX}'
    counter = 1
    while candidate.exists():
        candidate = out_dir / f'{base}-{counter}{SNAPSHOT_SUFFIX}'
        counter += 1
    return candidate


def connect_read_only(path: Path) -> sqlite3.Connection:
    '''Open a database without allowing writes.'''
    uri = f'{path.resolve().as_uri()}?mode=ro'
    return sqlite3.connect(uri, uri=True)


def verify_database(path: Path) -> str:
    '''Run the SQLite integrity check and return the result string.'''
    connection = sqlite3.connect(path)
    try:
        row = connection.execute('PRAGMA integrity_check').fetchone()
    finally:
        connection.close()
    result = str(row[0]) if row else 'unknown'
    if result != 'ok':
        raise BackupError(f'integrity check failed: {result}')
    return result


def existing_snapshots(out_dir: Path, source: Path) -> list[Path]:
    '''Return snapshots for one source in name order.'''
    stem = snapshot_stem(source)
    pattern = f'{stem}-*{SNAPSHOT_SUFFIX}'
    return sorted(out_dir.glob(pattern), key=lambda path: path.name)


def prune_snapshots(out_dir: Path, source: Path, keep: int) -> list[Path]:
    '''Delete older snapshots and return the removed paths.'''
    if keep < 1:
        raise ValueError('keep must be at least 1')
    snapshots = existing_snapshots(out_dir, source)
    excess = snapshots[:-keep] if len(snapshots) > keep else []
    removed: list[Path] = []
    for path in excess:
        path.unlink()
        removed.append(path)
    return removed


def backup_database(
    source: Path,
    out_dir: Path,
    keep: int,
    moment: datetime | None = None,
) -> dict[str, Any]:
    '''Copy a live database, verify the copy, and apply retention.'''
    if keep < 1:
        raise ValueError('keep must be at least 1')
    if not source.is_file():
        raise BackupError(f'database not found: {source}')
    out_dir.mkdir(parents=True, exist_ok=True)
    destination = choose_snapshot_path(out_dir, source, moment)
    source_connection = connect_read_only(source)
    destination_connection = sqlite3.connect(destination)
    try:
        source_connection.backup(destination_connection)
        destination_connection.commit()
    except sqlite3.Error as exc:
        destination_connection.close()
        source_connection.close()
        if destination.exists():
            destination.unlink()
        raise BackupError(f'backup failed: {exc}') from exc
    destination_connection.close()
    source_connection.close()
    integrity = verify_database(destination)
    removed = prune_snapshots(out_dir, source, keep)
    return {
        'source': str(source),
        'snapshot': str(destination),
        'bytes': destination.stat().st_size,
        'integrity': integrity,
        'removed': [path.name for path in removed],
    }
