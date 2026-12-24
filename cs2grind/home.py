"""Где лежат прогресс и настройки.

Папка общая для всех версий, поэтому обновление программы ничего не теряет.
При первом запуске прогресс копируется из старой папки программы; оригинал не меняется.
"""
from __future__ import annotations

import logging
import os
import shutil
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path

log = logging.getLogger(__name__)
KEEP_BACKUPS = 7


def home_dir() -> Path:
    if custom := os.environ.get("CS2GRIND_HOME"):
        return Path(custom)
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "CS2 Grind"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "cs2-grind"


def _folders(path: Path) -> list[Path]:
    try:
        return [p for p in path.iterdir() if p.is_dir() and not p.name.startswith(".")]
    except OSError:
        return []


def _used_at(root: Path) -> float:
    files = [root / "data" / name for name in ("profile.db", "profile.db-wal")]
    return max((f.stat().st_mtime for f in files if f.exists()), default=0)


def find_old(root: Path) -> Path | None:
    """Папка прошлой версии: эта же или соседняя. Если их несколько, берём ту, где играли последней."""
    near = {root}
    for base in {root.parent, root.parent.parent}:  # архив распаковывается в папку внутри папки
        for folder in _folders(base):
            near |= {folder, *_folders(folder)}
    found = [(used, folder) for folder in near if (used := _used_at(folder))]
    return max(found, key=lambda item: item[0])[1] if found else None


def _copy_db(source: Path, target: Path) -> None:
    """Копия через SQLite: рядом с базой может лежать WAL с последними записями."""
    part = target.with_suffix(".part")
    part.unlink(missing_ok=True)
    with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(part)) as dst:
        src.backup(dst)
    os.replace(part, target)


def prepare(root: Path, home: Path) -> Path | None:
    """Переносит прогресс прошлой версии. Возвращает папку, откуда он взят."""
    home.mkdir(parents=True, exist_ok=True)
    if (home / "profile.db").exists():
        return None
    old = find_old(root)
    if not old:
        return None
    for source, name in ((old / "config.json", "config.json"), (old / "data" / "c4.png", "c4.png")):
        if source.exists() and not (home / name).exists():
            shutil.copyfile(source, home / name)
    _copy_db(old / "data" / "profile.db", home / "profile.db")  # последней: её наличие означает, что перенос закончен
    log.info("Прогресс перенесён из %s", old)
    return old


def backup(home: Path) -> None:
    """Одна копия базы в день, храним последние семь."""
    source, folder = home / "profile.db", home / "backups"
    if not source.exists():
        return
    target = folder / f"profile-{time.strftime('%Y-%m-%d')}.db"
    try:
        folder.mkdir(exist_ok=True)
        if not target.exists():
            _copy_db(source, target)
        for extra in sorted(folder.glob("profile-*.db"))[:-KEEP_BACKUPS]:
            extra.unlink()
    except (OSError, sqlite3.Error) as exc:
        log.warning("Не удалось сделать копию базы: %s", exc)
