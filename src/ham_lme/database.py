"""SQLite connection and explicit schema migration."""
import sqlite3
import os
import tempfile
from pathlib import Path
import logging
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
    """
    CREATE TABLE exam_session (
        id INTEGER PRIMARY KEY,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        completed_at TEXT
    );
    CREATE TABLE exam_question (
        session_id INTEGER NOT NULL REFERENCES exam_session(id),
        position INTEGER NOT NULL CHECK(position >= 0),
        question_id INTEGER NOT NULL REFERENCES question(id),
        snapshot TEXT NOT NULL,
        PRIMARY KEY(session_id, position),
        UNIQUE(session_id, question_id)
    );
    CREATE TABLE attempt (
        session_id INTEGER NOT NULL,
        position INTEGER NOT NULL,
        displayed_choice TEXT NOT NULL CHECK(displayed_choice IN ('A','B','C','D')),
        original_choice TEXT NOT NULL CHECK(original_choice IN ('A','B','C','D')),
        confidence TEXT NOT NULL CHECK(confidence IN ('C','R','E','G')),
        correct INTEGER NOT NULL CHECK(correct IN (0,1)),
        elapsed_seconds REAL NOT NULL CHECK(elapsed_seconds >= 0),
        answered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(session_id, position),
        FOREIGN KEY(session_id, position) REFERENCES exam_question(session_id, position)
    );
    """,
    """
    CREATE TABLE pool_provenance (
        pool_id INTEGER PRIMARY KEY REFERENCES pool(id),
        source_checksum TEXT NOT NULL,
        installed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(source_checksum)
    );
    CREATE TABLE withdrawn_question (
        pool_id INTEGER NOT NULL REFERENCES pool(id),
        official_id TEXT NOT NULL,
        checksum TEXT NOT NULL,
        PRIMARY KEY(pool_id, official_id)
    );
    CREATE TABLE pool_figure (
        pool_id INTEGER NOT NULL REFERENCES pool(id),
        figure_id TEXT NOT NULL,
        checksum TEXT NOT NULL,
        image BLOB NOT NULL,
        PRIMARY KEY(pool_id, figure_id)
    );
    CREATE TABLE question_provenance (
        question_id INTEGER PRIMARY KEY REFERENCES question(id),
        checksum TEXT NOT NULL,
        citation TEXT NOT NULL
    );
    """,
    """
    ALTER TABLE attempt RENAME TO attempt_v3;
    ALTER TABLE exam_question RENAME TO exam_question_v3;
    CREATE TABLE exam_question (
        session_id INTEGER NOT NULL REFERENCES exam_session(id),
        position INTEGER NOT NULL CHECK(position >= 0),
        question_id INTEGER NOT NULL REFERENCES question(id),
        snapshot TEXT NOT NULL,
        PRIMARY KEY(session_id, position)
    );
    INSERT INTO exam_question SELECT * FROM exam_question_v3;
    CREATE TABLE attempt (
        session_id INTEGER NOT NULL,
        position INTEGER NOT NULL,
        displayed_choice TEXT NOT NULL CHECK(displayed_choice IN ('A','B','C','D')),
        original_choice TEXT NOT NULL CHECK(original_choice IN ('A','B','C','D')),
        confidence TEXT NOT NULL CHECK(confidence IN ('C','R','E','G')),
        correct INTEGER NOT NULL CHECK(correct IN (0,1)),
        elapsed_seconds REAL NOT NULL CHECK(elapsed_seconds >= 0),
        answered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(session_id, position),
        FOREIGN KEY(session_id, position) REFERENCES exam_question(session_id, position)
    );
    INSERT INTO attempt SELECT * FROM attempt_v3;
    DROP TABLE attempt_v3;
    DROP TABLE exam_question_v3;
    CREATE INDEX exam_question_identity ON exam_question(question_id);
    CREATE TABLE question_mastery (
        question_id INTEGER PRIMARY KEY REFERENCES question(id),
        status TEXT NOT NULL CHECK(status IN ('mastered','reinforcing')),
        level INTEGER NOT NULL CHECK(level >= 0)
    );
    INSERT INTO question_mastery(question_id, status, level)
    SELECT q.question_id,
           CASE WHEN MIN(a.correct = 1 AND a.confidence IN ('C','R')) = 1
                THEN 'mastered' ELSE 'reinforcing' END,
           CASE WHEN MIN(a.correct = 1 AND a.confidence IN ('C','R')) = 1
                THEN 4 ELSE 0 END
    FROM exam_question q JOIN attempt a
      ON a.session_id=q.session_id AND a.position=q.position
    GROUP BY q.question_id;
    """,

    """
    CREATE TABLE mastery_policy (
        session_id INTEGER PRIMARY KEY REFERENCES exam_session(id),
        backoff TEXT NOT NULL,
        max_cycles INTEGER CHECK(max_cycles IS NULL OR max_cycles > 0)
    );
    CREATE TABLE mastery_event (
        session_id INTEGER NOT NULL,
        position INTEGER NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('mastered','reinforcing','deferred')),
        level INTEGER NOT NULL CHECK(level >= 0),
        failed_cycles INTEGER NOT NULL CHECK(failed_cycles >= 0),
        due INTEGER,
        PRIMARY KEY(session_id, position),
        FOREIGN KEY(session_id, position) REFERENCES attempt(session_id, position)
    );
    """,
    """
    CREATE TABLE adaptive_exam (
        session_id INTEGER PRIMARY KEY REFERENCES exam_session(id),
        shuffle_answers INTEGER NOT NULL CHECK(shuffle_answers IN (0,1)),
        outcome TEXT
    );
    CREATE TABLE adaptive_candidate (
        session_id INTEGER NOT NULL REFERENCES adaptive_exam(session_id),
        question_id INTEGER NOT NULL REFERENCES question(id),
        ordinal INTEGER NOT NULL,
        initial INTEGER NOT NULL CHECK(initial IN (0,1)),
        snapshot TEXT NOT NULL,
        PRIMARY KEY(session_id, question_id)
    );
    """,
    """
    ALTER TABLE adaptive_candidate ADD COLUMN entry_status TEXT
        CHECK(entry_status IN ('unseen','reinforcing','mastered'));
    """,
    """
    ALTER TABLE adaptive_exam ADD COLUMN final_report TEXT;
    """,
    """
    ALTER TABLE mastery_event ADD COLUMN prior_status TEXT;
    ALTER TABLE mastery_event ADD COLUMN prior_level INTEGER;
    """,
    """
    ALTER TABLE exam_session ADD COLUMN source_session_id INTEGER REFERENCES exam_session(id) ON DELETE SET NULL;
    """,
    """
    ALTER TABLE exam_session ADD COLUMN name TEXT;
    ALTER TABLE exam_session ADD COLUMN name_key TEXT;
    ALTER TABLE exam_session ADD COLUMN archived_at TEXT;
    CREATE UNIQUE INDEX session_name_key ON exam_session(name_key);
    """,
    """
    ALTER TABLE exam_session ADD COLUMN presentation_options TEXT;
    """,
    """
    ALTER TABLE attempt ADD COLUMN timing_quality TEXT NOT NULL DEFAULT 'unknown'
        CHECK(timing_quality IN ('unknown','measured','interrupted'));
    """,
    """
    ALTER TABLE exam_session ADD COLUMN selection_telemetry TEXT;
    """,
    """
    CREATE TABLE exam_group (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        name_key TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        archived_at TEXT,
        folded INTEGER NOT NULL DEFAULT 1 CHECK(folded IN (0,1))
    );
    CREATE TABLE exam_group_target (
        group_id INTEGER NOT NULL REFERENCES exam_group(id) ON DELETE CASCADE,
        question_id INTEGER NOT NULL REFERENCES question(id),
        PRIMARY KEY(group_id, question_id)
    );
    CREATE TABLE exam_group_member (
        group_id INTEGER NOT NULL REFERENCES exam_group(id) ON DELETE CASCADE,
        session_id INTEGER NOT NULL UNIQUE REFERENCES exam_session(id) ON DELETE CASCADE,
        ordinal INTEGER NOT NULL CHECK(ordinal >= 0),
        PRIMARY KEY(group_id, ordinal)
    );
    """,
    """
    CREATE TABLE instructional_article (
        id TEXT PRIMARY KEY,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE instructional_revision (
        id INTEGER PRIMARY KEY,
        article_id TEXT NOT NULL REFERENCES instructional_article(id),
        revision INTEGER NOT NULL CHECK(revision > 0),
        title TEXT NOT NULL,
        body TEXT NOT NULL,
        provenance TEXT NOT NULL,
        license TEXT NOT NULL,
        references_json TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(article_id, revision)
    );
    CREATE TABLE instructional_question (
        revision_id INTEGER NOT NULL REFERENCES instructional_revision(id),
        question_id INTEGER NOT NULL REFERENCES question(id),
        PRIMARY KEY(revision_id, question_id)
    );
    CREATE INDEX instructional_by_question ON instructional_question(question_id);
    """,
    """
    CREATE TABLE instructional_review (
        id INTEGER PRIMARY KEY,
        revision_id INTEGER NOT NULL REFERENCES instructional_revision(id),
        status TEXT NOT NULL CHECK(status IN
            ('draft','validated','reviewed','approved','disputed','superseded')),
        reviewer TEXT NOT NULL,
        notes TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX instructional_review_revision ON instructional_review(revision_id,id);
    """,
    """
    CREATE TABLE instructional_access (
        session_id INTEGER NOT NULL,
        position INTEGER NOT NULL,
        revision_id INTEGER NOT NULL REFERENCES instructional_revision(id),
        phase TEXT NOT NULL CHECK(phase IN ('before','after')),
        accessed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(session_id,position,revision_id,phase),
        FOREIGN KEY(session_id,position) REFERENCES exam_question(session_id,position)
            ON DELETE CASCADE
    );
    """,
    """
    CREATE TABLE instructional_reconciliation (
        revision_id INTEGER NOT NULL REFERENCES instructional_revision(id),
        old_question_id INTEGER NOT NULL REFERENCES question(id),
        pool_id INTEGER NOT NULL REFERENCES pool(id),
        status TEXT NOT NULL CHECK(status IN ('carried','changed','ambiguous','withdrawn','missing')),
        new_question_id INTEGER REFERENCES question(id),
        PRIMARY KEY(revision_id,old_question_id,pool_id)
    );
    """,
    """
    CREATE TABLE instructional_association_review (
        id INTEGER PRIMARY KEY,
        revision_id INTEGER NOT NULL,
        old_question_id INTEGER NOT NULL,
        pool_id INTEGER NOT NULL,
        target_question_id INTEGER REFERENCES question(id),
        reviewer TEXT NOT NULL,
        notes TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(revision_id,old_question_id,pool_id),
        FOREIGN KEY(revision_id,old_question_id,pool_id)
            REFERENCES instructional_reconciliation(revision_id,old_question_id,pool_id)
    );
    """,
    """
    ALTER TABLE adaptive_exam ADD COLUMN focused INTEGER NOT NULL DEFAULT 0
        CHECK(focused IN (0,1));
    CREATE TABLE adaptive_mixer (
        session_id INTEGER NOT NULL,
        position INTEGER NOT NULL,
        decision TEXT CHECK(decision IN ('pending','reinforce','defer')),
        PRIMARY KEY(session_id,position),
        FOREIGN KEY(session_id,position) REFERENCES exam_question(session_id,position)
            ON DELETE CASCADE
    );
    """,
    """
    CREATE TABLE program (
        code TEXT NOT NULL PRIMARY KEY CHECK(length(code)>0 AND code=trim(code)),
        label TEXT NOT NULL CHECK(length(trim(label))>0)
    );
    CREATE TABLE qualification (
        program_code TEXT NOT NULL REFERENCES program(code),
        code TEXT NOT NULL CHECK(length(code)>0 AND code=trim(code)),
        label TEXT NOT NULL CHECK(length(trim(label))>0),
        ordinal INTEGER NOT NULL DEFAULT 0 CHECK(ordinal>=0),
        PRIMARY KEY(program_code,code)
    );
    CREATE TABLE subject (
        program_code TEXT NOT NULL REFERENCES program(code),
        code TEXT NOT NULL CHECK(length(code)>0 AND code=trim(code)),
        label TEXT NOT NULL CHECK(length(trim(label))>0),
        parent_code TEXT,
        ordinal INTEGER NOT NULL DEFAULT 0 CHECK(ordinal>=0),
        PRIMARY KEY(program_code,code),
        FOREIGN KEY(program_code,parent_code) REFERENCES subject(program_code,code),
        CHECK(parent_code IS NULL OR parent_code<>code)
    );
    CREATE INDEX subject_children ON subject(program_code,parent_code,ordinal,code);
    -- Parents must already exist, including within multi-row inserts.
    -- Structural identities are immutable in this first catalog slice.
    CREATE TRIGGER subject_existing_parent BEFORE INSERT ON subject
    WHEN NEW.parent_code IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM subject WHERE program_code=NEW.program_code AND code=NEW.parent_code
    )
    BEGIN
        SELECT RAISE(ABORT,'Subject parent must already exist in the same program');
    END;
    CREATE TRIGGER subject_immutable_structure BEFORE UPDATE OF program_code,code,parent_code ON subject
    WHEN NEW.program_code IS NOT OLD.program_code OR NEW.code IS NOT OLD.code
         OR NEW.parent_code IS NOT OLD.parent_code
    BEGIN
        SELECT RAISE(ABORT,'Subject identity and parent are immutable');
    END;
    INSERT INTO program(code,label) VALUES ('amateur-radio','Amateur radio');
    INSERT INTO qualification(program_code,code,label,ordinal) VALUES
        ('amateur-radio','T','Technician',0),
        ('amateur-radio','G','General',1),
        ('amateur-radio','E','Amateur Extra',2);
    -- A compatibility projection, not a second source of pool identity.
    -- All existing pool rows (including synthetic and superseded revisions)
    -- are radio pools until the generalized pool-storage migration.
    CREATE VIEW legacy_pool_scope AS
        SELECT id AS pool_id, 'amateur-radio' AS program_code,
               license_class AS qualification_code FROM pool;
    """,
)

def connect(path):
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection

def _backup_before_migration(db, path, version):
    """Create a private, verified SQLite snapshot, including committed WAL data."""
    path = Path(path)
    fd, name = tempfile.mkstemp(prefix=path.name + f".schema-{version}-",
                                suffix=".bak", dir=path.parent)
    os.close(fd)
    try:
        with closing(sqlite3.connect(name)) as backup:
            db.backup(backup)
            if backup.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Migration backup failed integrity check")
            if backup.execute("PRAGMA user_version").fetchone()[0] != version:
                raise ValueError("Migration backup schema version changed")
        with open(name, "rb") as snapshot:
            os.fsync(snapshot.fileno())
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise
    return name


def migrate(path):
    """Back up existing databases and apply all pending migrations atomically."""
    existed = Path(path).exists() and Path(path).stat().st_size > 0
    with closing(connect(path)) as db:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        target = len(MIGRATIONS)
        if version > target:
            raise ValueError("Database schema is newer than this application")
        if version == target:
            return []
        if existed:
            backup = _backup_before_migration(db, path, version)
            logging.getLogger(__name__).warning(
                "Database migration %s -> %s; verified backup: %s", version, target, backup)
        try:
            db.executescript("BEGIN IMMEDIATE;\n" +
                             "\n".join(MIGRATIONS[version:]) +
                             f"\nPRAGMA user_version = {target};\nCOMMIT;")
        except BaseException:
            db.rollback()
            raise
        return list(range(version + 1, target + 1))
