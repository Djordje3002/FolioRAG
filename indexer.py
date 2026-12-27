"""Content-addressed Markdown snapshots with workspace-scoped retrieval."""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import sqlite3


@dataclass(frozen=True)
class Passage:
    path: str
    revision: str
    section: str
    line: int
    end: int
    text: str

    @property
    def location(self):
        return f"{self.path}#L{self.line}-L{self.end}"


def split_markdown(text, limit=115):
    """Paragraph-aligned windows. Long paragraphs split on line boundaries."""
    section, lines, start, size = "Overview", [], 1, 0
    for n, raw in enumerate([*text.splitlines(), ""], 1):
        line = raw.strip()
        heading = line.startswith("#") and line.lstrip("#").startswith(" ")
        if lines and (heading or not line or size + len(line.split()) > limit):
            yield section, start, n - 1, "\n".join(lines)
            lines, size = [], 0
        if heading:
            section = line.lstrip("# ").strip()
        elif line:
            if not lines:
                start = n
            lines.append(raw)
            size += len(line.split())


SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots(
    id INTEGER PRIMARY KEY, workspace TEXT NOT NULL, digest TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS files(
    snapshot INTEGER REFERENCES snapshots, path TEXT, revision TEXT,
    PRIMARY KEY(snapshot, path));
CREATE TABLE IF NOT EXISTS chunks(
    revision TEXT, section TEXT, start INTEGER, end INTEGER, body TEXT,
    PRIMARY KEY(revision, start));
"""


def ingest(db: sqlite3.Connection, root: Path, workspace: str) -> int:
    """Publish the full manifest in one transaction. Unchanged chunks are reused."""
    if not workspace or not root.is_dir():
        raise ValueError("Workspace and directory required")
    manifest = {}
    for path in sorted(root.rglob("*.md")):
        if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink():
            raise ValueError("Source escapes corpus")
        data = path.read_bytes()
        manifest[path.relative_to(root).as_posix()] = (
            hashlib.sha256(data).hexdigest(), data.decode("utf-8")
        )
    fingerprint = hashlib.sha256(repr([(p, r) for p, (r, _) in manifest.items()]).encode()).hexdigest()
    db.executescript(SCHEMA)
    with db:
        db.execute("BEGIN IMMEDIATE")
        last = db.execute("SELECT id,digest FROM snapshots WHERE workspace=? ORDER BY id DESC LIMIT 1",
                          (workspace,)).fetchone()
        if last and last[1] == fingerprint:
            return last[0]
        rev = db.execute("INSERT INTO snapshots(workspace,digest) VALUES (?,?)",
                         (workspace, fingerprint)).lastrowid
        for path, (digest, text) in manifest.items():
            db.execute("INSERT INTO files VALUES (?,?,?)", (rev, path, digest))
            if not db.execute("SELECT 1 FROM chunks WHERE revision=?", (digest,)).fetchone():
                db.executemany("INSERT INTO chunks VALUES (?,?,?,?,?)",
                               ((digest, *chunk) for chunk in split_markdown(text)))
    return rev


def load(db, workspace, snapshot) -> list[Passage]:
    rows = db.execute("""
        SELECT f.path, c.revision, c.section, c.start, c.end, c.body
          FROM snapshots s JOIN files f ON s.id=f.snapshot
          JOIN chunks c ON c.revision=f.revision
         WHERE s.workspace=? AND s.id=? ORDER BY f.path, c.start
    """, (workspace, snapshot))
    return [Passage(*row) for row in rows]
