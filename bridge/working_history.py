"""Verified save snapshots for undo and redo on one working copy."""
from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path

from engines.common import atomic_replace_file, sha256_file

MAX_EDITS = 20
_DIGEST = re.compile(r"[0-9a-f]{64}")


class WorkingHistory:
    def __init__(self, work: Path, digest: str):
        self.work = work
        self.folder = work.parent / "history"
        self.manifest = self.folder / "timeline.json"
        self.digest = digest
        self.entries, self.cursor = self._read()

    def _read(self):
        try:
            record = json.loads(self.manifest.read_text(encoding="utf-8"))
            # If a previous write stopped mid-transaction, the save identifies
            # which side of the pending operation made it to disk.
            pending = record.get("pending")
            if pending and pending["after"] == self.digest:
                record = pending
            entries, cursor = record["entries"], record["cursor"]
            if (isinstance(entries, list) and 0 <= cursor < len(entries) <= MAX_EDITS + 1
                    and all(_DIGEST.fullmatch(entry["hash"]) and isinstance(entry["label"], str) for entry in entries)
                    and entries[cursor]["hash"] == self.digest):
                return entries, cursor
        except (OSError, ValueError, AttributeError, KeyError, TypeError):
            pass
        return [{"hash": self.digest, "label": ""}], 0

    def status(self):
        undo = self.entries[self.cursor]["label"] if self.cursor > 0 else ""
        redo = self.entries[self.cursor + 1]["label"] if self.cursor + 1 < len(self.entries) else ""
        timeline = []
        for index, entry in enumerate(self.entries):
            timeline.append({
                "index": index,
                "label": entry.get("label") or ("Opened save" if index == 0 else f"Edit {index}"),
                "hash": entry["hash"][:12],
                "current": index == self.cursor,
            })
        return {
            "undo": undo,
            "redo": redo,
            "cursor": self.cursor,
            "length": len(self.entries),
            "timeline": timeline,
        }

    def _snapshot(self, digest):
        return self.folder / (digest + ".sav")

    def _store(self, path, digest):
        dest = self._snapshot(digest)
        if not dest.is_file() or sha256_file(dest) != digest:
            atomic_replace_file(path, dest)
        if sha256_file(dest) != digest:
            raise ValueError("The undo history changed while it was being copied. Try again.")

    def _write(self, record):
        self.folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=self.folder) as folder:
            temp = Path(folder) / self.manifest.name
            temp.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
            temp.replace(self.manifest)

    def _transition(self, source, entries, cursor):
        after = entries[cursor]["hash"]
        if sha256_file(self.work) != self.digest or sha256_file(source) != after:
            raise ValueError("This save or its undo history changed. Open the save again.")
        final = {"entries": entries, "cursor": cursor}
        self._write({"entries": self.entries, "cursor": self.cursor, "pending": {**final, "after": after}})
        atomic_replace_file(source, self.work)
        try:
            self._write(final)
        except OSError:
            return  # The pending manifest can still be resolved on reopen.
        retain = {entry["hash"] for entry in entries}
        try:
            for snapshot in self.folder.glob("*.sav"):
                if _DIGEST.fullmatch(snapshot.stem) and snapshot.stem not in retain:
                    snapshot.unlink(missing_ok=True)
        except OSError:
            pass

    def commit(self, edited, label):
        if sha256_file(self.work) != self.digest:
            raise ValueError("This save changed while the edit was running. Open it again.")
        digest = sha256_file(edited)
        if digest == self.digest:
            return
        self._store(self.work, self.digest)
        self._store(edited, digest)
        entries = (self.entries[: self.cursor + 1] + [{"hash": digest, "label": label}])[-(MAX_EDITS + 1):]
        self._transition(self._snapshot(digest), entries, len(entries) - 1)

    def target(self, direction):
        cursor = self.cursor + (-1 if direction == "undo" else 1)
        if not 0 <= cursor < len(self.entries):
            raise ValueError(f"Nothing to {direction}")
        digest = self.entries[cursor]["hash"]
        snapshot = self._snapshot(digest)
        if not snapshot.is_file() or sha256_file(snapshot) != digest:
            raise ValueError("Undo history is missing or damaged. Open the save again.")
        label = self.entries[max(cursor, self.cursor)]["label"]
        return cursor, snapshot, label

    def restore(self, verified, cursor):
        self._transition(verified, self.entries, cursor)
