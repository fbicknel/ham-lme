"""SQLite connection and explicit schema migration."""
import sqlite3
from contextlib import closing

MIGRATIONS = (
    """
    CREATE TABLE pool (
        id INTEGER PRIMARY KEY,
        license_class TEXT NOT NULL CHECK (license_class IN ('T','G','E')),
        revision TEXT NOT NULL,
        effective_from TEXT NOT NULL,
        effective_to TEXT NOT NULL,
        source TEXT NOT NULL,
        synthetic INTEGER NOT NULL CHECK (synthetic IN (0,1)),
        UNIQUE (license_class, revision, synthetic),
        CHECK (effective_from <= effective_to)
    );
    CREATE TABLE question (
        id INTEGER PRIMARY KEY,
        pool_id INTEGER NOT NULL REFERENCES pool(id),
        official_id TEXT NOT NULL,
        wording TEXT NOT NULL,
        correct_choice TEXT NOT NULL CHECK (correct_choice IN ('A','B','C','D')),
        withdrawn INTEGER NOT NULL DEFAULT 0 CHECK (withdrawn IN (0,1)),
        shuffle_safe INTEGER NOT NULL DEFAULT 1 CHECK (shuffle_safe IN (0,1)),
        figure TEXT,
        UNIQUE (pool_id, official_id),
        FOREIGN KEY (id, correct_choice) REFERENCES choice(question_id, letter)
            DEFERRABLE INITIALLY DEFERRED
    );
    CREATE TABLE choice (
        question_id INTEGER NOT NULL REFERENCES question(id),
        letter TEXT NOT NULL CHECK (letter IN ('A','B','C','D')),
        wording TEXT NOT NULL,
        PRIMARY KEY (question_id, letter)
    );
    CREATE TABLE topic (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL UNIQUE
    );
    CREATE TABLE question_topic (
        question_id INTEGER NOT NULL REFERENCES question(id),
        topic_id INTEGER NOT NULL REFERENCES topic(id),
        is_primary INTEGER NOT NULL CHECK (is_primary IN (0,1)),
        PRIMARY KEY (question_id, topic_id)
    );
    CREATE UNIQUE INDEX one_primary_topic ON question_topic(question_id)
        WHERE is_primary = 1;
    """,
)

def connect(path):
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection

def migrate(path):
    """Apply pending migrations atomically; return applied version numbers."""
    applied = []
    with closing(connect(path)) as db:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version > len(MIGRATIONS):
            raise ValueError("Database schema is newer than this application")
        for number in range(version + 1, len(MIGRATIONS) + 1):
            try:
                db.executescript("BEGIN IMMEDIATE;\n" + MIGRATIONS[number - 1]
                                 + f"\nPRAGMA user_version = {number};\nCOMMIT;")
            except sqlite3.Error:
                db.rollback()
                raise
            applied.append(number)
    return applied
