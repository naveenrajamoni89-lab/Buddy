"""Transactional local notes, document index and retrieval."""
from contextlib import contextmanager
from hashlib import sha256
from math import fsum
from pathlib import Path
import re
import sqlite3
import struct

from .extract import KnowledgeError

SCHEMA = """
CREATE TABLE IF NOT EXISTS notes(
    id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS documents(
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, digest TEXT NOT NULL,
    UNIQUE(name, digest)
);
CREATE TABLE IF NOT EXISTS chunks(
    id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    location TEXT NOT NULL, text TEXT NOT NULL, embedding_model TEXT, vector BLOB
);
CREATE INDEX IF NOT EXISTS chunks_document ON chunks(document_id);
CREATE INDEX IF NOT EXISTS chunks_embedding ON chunks(embedding_model);
CREATE VIRTUAL TABLE IF NOT EXISTS chunk_search USING fts5(text, tokenize='unicode61');
"""
STOP = {"a", "an", "and", "are", "for", "in", "is", "of", "on", "the", "to", "what", "where", "which"}
SOURCE = (
    "SELECT c.id AS chunk_id, d.id AS document_id, d.name, c.location, c.text "
    "FROM chunks c JOIN documents d ON d.id = c.document_id"
)


class KnowledgeStore:
    def __init__(self, directory: Path):
        self.path = directory / "knowledge.sqlite3"

    @contextmanager
    def database(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("PRAGMA secure_delete = ON")
            db.executescript(SCHEMA)
            with db:
                db.execute("BEGIN")
                yield db
        finally:
            db.close()

    def note(self, kind, text=None, item=None):
        with self.database() as db:
            if kind == "notes":
                return [dict(row) for row in db.execute("SELECT id, text FROM notes ORDER BY id DESC LIMIT 50")]
            if kind == "remember":
                return db.execute("INSERT INTO notes(text) VALUES (?)", (text,)).lastrowid
            if kind == "update_note":
                cursor = db.execute("UPDATE notes SET text = ? WHERE id = ?", (text, item))
            else:
                cursor = db.execute("DELETE FROM notes WHERE id = ?", (item,))
            if cursor.rowcount != 1:
                raise KnowledgeError("That note ID was not found.")
            return item

    def documents(self):
        with self.database() as db:
            rows = db.execute(
                """SELECT d.id, d.name, COUNT(c.id) AS chunks, COUNT(c.vector) AS embedded_chunks
                   FROM documents d JOIN chunks c ON c.document_id = d.id
                   GROUP BY d.id ORDER BY d.id DESC LIMIT 100"""
            )
            return [dict(row) for row in rows]

    def has_embeddings(self):
        with self.database() as db:
            return db.execute("SELECT 1 FROM chunks WHERE embedding_model IS NOT NULL LIMIT 1").fetchone() is not None

    def ingest(self, name, payload, chunks, embeddings=None):
        digest = sha256(payload).hexdigest()
        with self.database() as db:
            inserted = db.execute("INSERT OR IGNORE INTO documents(name,digest) VALUES (?,?)", (name, digest))
            if inserted.rowcount == 0:
                item = db.execute("SELECT id FROM documents WHERE name = ? AND digest = ?", (name, digest)).fetchone()["id"]
                if embeddings:
                    model, vectors = embeddings
                    rows = db.execute(
                        "SELECT id, location, text FROM chunks WHERE document_id = ? ORDER BY id", (item,)
                    ).fetchall()
                    if [(row["location"], row["text"]) for row in rows] == chunks:
                        db.executemany(
                            "UPDATE chunks SET embedding_model = ?, vector = ? WHERE id = ?",
                            [(model, pack(vector), row["id"]) for row, vector in zip(rows, vectors, strict=True)],
                        )
                count, embedded = db.execute("SELECT COUNT(*),COUNT(vector) FROM chunks WHERE document_id = ?", (item,)).fetchone()
                return {"id": item, "name": name, "existing": True, "chunks": count, "semantic": bool(embedded)}
            item = inserted.lastrowid
            model, vectors = embeddings if embeddings else (None, [None] * len(chunks))
            for (location, text), vector in zip(chunks, vectors, strict=True):
                row = db.execute(
                    "INSERT INTO chunks(document_id,location,text,embedding_model,vector) VALUES (?,?,?,?,?)",
                    (item, location, text, model, pack(vector) if vector else None),
                ).lastrowid
                db.execute("INSERT INTO chunk_search(rowid,text) VALUES (?,?)", (row, text))
            return {"id": item, "name": name, "existing": False, "chunks": len(chunks), "semantic": bool(embeddings)}

    def remove(self, item):
        with self.database() as db:
            db.execute("DELETE FROM chunk_search WHERE rowid IN (SELECT id FROM chunks WHERE document_id = ?)", (item,))
            if db.execute("DELETE FROM documents WHERE id = ?", (item,)).rowcount != 1:
                raise KnowledgeError("That document ID was not found.")

    def excerpts(self, item):
        with self.database() as db:
            rows = db.execute(SOURCE + " WHERE d.id = ? ORDER BY c.id LIMIT 4", (item,)).fetchall()
        if not rows:
            raise KnowledgeError("That document ID was not found.")
        return [dict(row) for row in rows]

    def search(self, query, embedding=None):
        words = list(dict.fromkeys(re.findall(r"[^\W_]+", query.casefold())))
        terms = [word for word in words if word not in STOP] or words
        expression = " OR ".join(f'"{word}"' for word in terms[:16])
        with self.database() as db:
            lexical = db.execute(
                """SELECT rowid FROM chunk_search WHERE chunk_search MATCH ?
                   ORDER BY bm25(chunk_search), rowid LIMIT 24""", (expression,)
            ).fetchall() if expression else []
            ranks = {row["rowid"]: 1 / (12 + index) for index, row in enumerate(lexical)}
            if embedding:
                model, vector = embedding
                candidates = db.execute(
                    "SELECT id, vector FROM chunks WHERE embedding_model = ? ORDER BY id DESC LIMIT 3000", (model,)
                )
                scored = [(similarity(row["vector"], vector), row["id"]) for row in candidates]
                semantic = sorted((pair for pair in scored if pair[0] >= 0.40), reverse=True)[:24]
                for index, (_, chunk_id) in enumerate(semantic):
                    ranks[chunk_id] = ranks.get(chunk_id, 0) + 1 / (12 + index)
            ids = sorted(ranks, key=lambda key: (-ranks[key], key))[:6]
            if not ids:
                return []
            markers = ",".join("?" for _ in ids)
            rows = db.execute(SOURCE + f" WHERE c.id IN ({markers})", ids)
            found = {row["chunk_id"]: dict(row) for row in rows}
            return [found[key] for key in ids]


def pack(vector):
    return struct.pack(f"<{len(vector)}f", *vector)


def similarity(blob, reference):
    if len(blob) != 4 * len(reference):
        return -1
    vector = struct.unpack(f"<{len(reference)}f", blob)
    return fsum(left * right for left, right in zip(vector, reference, strict=True))

