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
    """
    DROP VIEW legacy_pool_scope;
    CREATE TABLE pool_v23 (
        id INTEGER PRIMARY KEY,
        license_class TEXT,
        revision TEXT NOT NULL,
        effective_from TEXT NOT NULL,
        effective_to TEXT NOT NULL,
        source TEXT NOT NULL,
        synthetic INTEGER NOT NULL CHECK(synthetic IN (0,1)),
        program_code TEXT NOT NULL DEFAULT 'amateur-radio',
        generic_qualification TEXT,
        qualification_code TEXT GENERATED ALWAYS AS
            (coalesce(license_class,generic_qualification)) VIRTUAL NOT NULL,
        CHECK(effective_from<=effective_to),
        CHECK((program_code='amateur-radio' AND license_class IS NOT NULL
               AND license_class IN ('T','G','E') AND generic_qualification IS NULL)
           OR (program_code<>'amateur-radio' AND license_class IS NULL
               AND generic_qualification IS NOT NULL)),
        UNIQUE(program_code,qualification_code,revision,synthetic),
        FOREIGN KEY(program_code,qualification_code) REFERENCES qualification(program_code,code)
    );
    INSERT INTO pool_v23(id,license_class,revision,effective_from,effective_to,source,synthetic)
        SELECT id,license_class,revision,effective_from,effective_to,source,synthetic FROM pool;
    DROP TABLE pool;
    ALTER TABLE pool_v23 RENAME TO pool;
    CREATE INDEX pool_effective_scope ON pool(program_code,qualification_code,synthetic,effective_from,id);
    CREATE VIEW legacy_pool_scope AS
        SELECT id AS pool_id,program_code,qualification_code FROM pool
        WHERE program_code='amateur-radio';
    CREATE TRIGGER pool_identity_immutable
    BEFORE UPDATE OF program_code,license_class,generic_qualification,synthetic ON pool
    WHEN NEW.program_code IS NOT OLD.program_code
      OR NEW.license_class IS NOT OLD.license_class
      OR NEW.generic_qualification IS NOT OLD.generic_qualification
      OR (OLD.program_code<>'amateur-radio' AND NEW.synthetic IS NOT OLD.synthetic)
    BEGIN
        SELECT RAISE(ABORT,'Pool scope identity is immutable');
    END;
    CREATE TABLE question_source_identity (
        question_id INTEGER PRIMARY KEY REFERENCES question(id),
        program_code TEXT NOT NULL REFERENCES program(code),
        synthetic INTEGER NOT NULL CHECK(synthetic IN (0,1)),
        source_namespace TEXT NOT NULL CHECK(length(trim(source_namespace))>0),
        source_question TEXT NOT NULL CHECK(length(trim(source_question))>0),
        source_revision TEXT NOT NULL CHECK(length(trim(source_revision))>0),
        UNIQUE(program_code,synthetic,source_namespace,source_question,source_revision)
    );
    CREATE TRIGGER question_source_scope BEFORE INSERT ON question_source_identity
    WHEN NOT EXISTS (
        SELECT 1 FROM question q JOIN pool p ON p.id=q.pool_id
        WHERE q.id=NEW.question_id AND p.program_code=NEW.program_code
          AND p.synthetic=NEW.synthetic AND p.program_code<>'amateur-radio'
    )
    BEGIN
        SELECT RAISE(ABORT,'Source identity must match the generalized owning pool');
    END;
    CREATE TRIGGER question_source_immutable BEFORE UPDATE ON question_source_identity
    BEGIN
        SELECT RAISE(ABORT,'Question source identity is immutable');
    END;
    CREATE TRIGGER generalized_question_owner_immutable BEFORE UPDATE OF pool_id ON question
    WHEN NEW.pool_id<>OLD.pool_id AND EXISTS (
        SELECT 1 FROM pool WHERE id IN (OLD.pool_id,NEW.pool_id)
          AND program_code<>'amateur-radio'
    )
    BEGIN
        SELECT RAISE(ABORT,'Generalized question ownership is immutable');
    END;
    CREATE TABLE shared_pool_question (
        pool_id INTEGER NOT NULL REFERENCES pool(id),
        question_id INTEGER NOT NULL REFERENCES question_source_identity(question_id),
        source_reference TEXT NOT NULL CHECK(length(trim(source_reference))>0),
        PRIMARY KEY(pool_id,question_id)
    );
    CREATE INDEX shared_question_pools ON shared_pool_question(question_id,pool_id);
    CREATE TRIGGER shared_pool_question_scope BEFORE INSERT ON shared_pool_question
    WHEN NOT EXISTS (
        SELECT 1 FROM pool p JOIN question_source_identity s
            ON s.program_code=p.program_code AND s.synthetic=p.synthetic
        JOIN question q ON q.id=s.question_id
        WHERE p.id=NEW.pool_id AND q.id=NEW.question_id
          AND p.id<>q.pool_id AND p.program_code<>'amateur-radio'
          AND q.withdrawn=0
    )
    BEGIN
        SELECT RAISE(ABORT,'Shared membership requires an active source identity in the same program and population type');
    END;
    CREATE TRIGGER shared_pool_question_immutable BEFORE UPDATE ON shared_pool_question
    BEGIN
        SELECT RAISE(ABORT,'Shared membership is immutable');
    END;
    CREATE VIEW pool_question_membership AS
        SELECT q.pool_id,q.id AS question_id
        FROM question q JOIN pool p ON p.id=q.pool_id
        WHERE p.program_code='amateur-radio' OR EXISTS (
            SELECT 1 FROM question_source_identity s WHERE s.question_id=q.id
        )
        UNION ALL
        SELECT pool_id,question_id FROM shared_pool_question;
    """,
    """
    CREATE TABLE content_source (
        id INTEGER PRIMARY KEY,
        namespace TEXT NOT NULL CHECK(length(trim(namespace))>0),
        kind TEXT NOT NULL CHECK(kind IN ('official','practice','synthetic')),
        synthetic INTEGER GENERATED ALWAYS AS (kind='synthetic') STORED,
        divisible INTEGER NOT NULL DEFAULT 0 CHECK(divisible IN (0,1)),
        radio_class TEXT CHECK(radio_class IN ('T','G','E')),
        UNIQUE(namespace,synthetic),
        CHECK(radio_class IS NULL OR (divisible=0 AND kind IN ('official','synthetic')))
    );
    CREATE TRIGGER source_identity_immutable BEFORE UPDATE ON content_source
    BEGIN SELECT RAISE(ABORT,'Source identity and divisibility are immutable'); END;
    INSERT INTO content_source(namespace,kind,radio_class)
        SELECT 'ncvec:'||code,'official',code FROM qualification WHERE program_code='amateur-radio'
        UNION ALL SELECT 'ncvec:'||code,'synthetic',code FROM qualification WHERE program_code='amateur-radio';

    DROP VIEW legacy_pool_scope;
    DROP VIEW pool_question_membership;
    DROP TRIGGER question_source_scope;
    DROP TRIGGER shared_pool_question_scope;
    DROP TRIGGER generalized_question_owner_immutable;
    DROP TRIGGER pool_identity_immutable;
    CREATE TABLE pool_v24 (
        id INTEGER PRIMARY KEY,
        license_class TEXT,
        revision TEXT NOT NULL,
        effective_from TEXT NOT NULL,
        effective_to TEXT NOT NULL,
        source TEXT NOT NULL,
        synthetic INTEGER NOT NULL CHECK(synthetic IN (0,1)),
        program_code TEXT DEFAULT 'amateur-radio',
        generic_qualification TEXT,
        qualification_code TEXT GENERATED ALWAYS AS
            (coalesce(license_class,generic_qualification)) VIRTUAL,
        source_id INTEGER REFERENCES content_source(id),
        CHECK(effective_from<=effective_to),
        CHECK((source_id IS NOT NULL AND program_code IS NULL
               AND license_class IS NULL AND generic_qualification IS NULL)
           OR (source_id IS NULL AND program_code IS NOT NULL AND
              ((program_code='amateur-radio' AND license_class IS NOT NULL
               AND license_class IN ('T','G','E') AND generic_qualification IS NULL)
               OR (program_code<>'amateur-radio' AND license_class IS NULL
               AND generic_qualification IS NOT NULL)))),
        UNIQUE(program_code,qualification_code,revision,synthetic),
        UNIQUE(source_id,revision),
        FOREIGN KEY(program_code,qualification_code) REFERENCES qualification(program_code,code)
    );
    INSERT INTO pool_v24(id,license_class,revision,effective_from,effective_to,source,synthetic,
                         program_code,generic_qualification)
        SELECT id,license_class,revision,effective_from,effective_to,source,synthetic,
               program_code,generic_qualification FROM pool;
    DROP TABLE pool;
    ALTER TABLE pool_v24 RENAME TO pool;
    CREATE INDEX pool_effective_scope ON pool(program_code,qualification_code,synthetic,effective_from,id);
    CREATE INDEX source_effective_scope ON pool(source_id,effective_from,id);
    CREATE VIEW legacy_pool_scope AS
        SELECT id AS pool_id,program_code,qualification_code FROM pool
        WHERE program_code='amateur-radio';
    CREATE TRIGGER pool_source_population BEFORE INSERT ON pool
    WHEN NEW.source_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM content_source WHERE id=NEW.source_id AND synthetic=NEW.synthetic
          AND radio_class IS NULL)
    BEGIN SELECT RAISE(ABORT,'Source pool population mismatch'); END;
    CREATE TRIGGER pool_identity_immutable
    BEFORE UPDATE OF program_code,license_class,generic_qualification,synthetic,source_id ON pool
    WHEN NEW.program_code IS NOT OLD.program_code OR NEW.license_class IS NOT OLD.license_class
      OR NEW.generic_qualification IS NOT OLD.generic_qualification
      OR NEW.source_id IS NOT OLD.source_id
      OR (OLD.program_code IS NOT 'amateur-radio' AND NEW.synthetic IS NOT OLD.synthetic)
    BEGIN SELECT RAISE(ABORT,'Pool scope identity is immutable'); END;
    CREATE TRIGGER question_source_scope BEFORE INSERT ON question_source_identity
    WHEN NOT EXISTS (
        SELECT 1 FROM question q JOIN pool p ON p.id=q.pool_id
        WHERE q.id=NEW.question_id AND p.program_code=NEW.program_code
          AND p.synthetic=NEW.synthetic AND p.program_code<>'amateur-radio'
    )
    BEGIN
        SELECT RAISE(ABORT,'Source identity must match the generalized owning pool');
    END;
    CREATE TRIGGER shared_pool_question_scope BEFORE INSERT ON shared_pool_question
    WHEN NOT EXISTS (
        SELECT 1 FROM pool p JOIN question_source_identity s
            ON s.program_code=p.program_code AND s.synthetic=p.synthetic
        JOIN question q ON q.id=s.question_id
        WHERE p.id=NEW.pool_id AND q.id=NEW.question_id
          AND p.id<>q.pool_id AND p.program_code<>'amateur-radio'
          AND q.withdrawn=0
    )
    BEGIN
        SELECT RAISE(ABORT,'Shared membership requires an active source identity in the same program and population type');
    END;
    CREATE TRIGGER generalized_question_owner_immutable BEFORE UPDATE OF pool_id ON question
    WHEN NEW.pool_id<>OLD.pool_id AND EXISTS (
        SELECT 1 FROM pool WHERE id IN (OLD.pool_id,NEW.pool_id)
          AND program_code IS NOT 'amateur-radio')
    BEGIN SELECT RAISE(ABORT,'Generalized question ownership is immutable'); END;
    CREATE VIEW pool_question_membership AS
        SELECT q.pool_id,q.id AS question_id
        FROM question q JOIN pool p ON p.id=q.pool_id
        WHERE p.program_code='amateur-radio' OR EXISTS (
            SELECT 1 FROM question_source_identity s WHERE s.question_id=q.id
        )
        UNION ALL
        SELECT pool_id,question_id FROM shared_pool_question;
    CREATE TABLE generalized_pool_provenance (
        pool_id INTEGER PRIMARY KEY REFERENCES pool(id),
        source_namespace TEXT NOT NULL CHECK(length(trim(source_namespace))>0),
        source_kind TEXT NOT NULL CHECK(source_kind IN ('official','practice','synthetic')),
        source_checksum TEXT NOT NULL CHECK(length(source_checksum)=64),
        manifest_checksum TEXT NOT NULL CHECK(length(manifest_checksum)=64),
        installed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TRIGGER generalized_pool_provenance_scope BEFORE INSERT ON generalized_pool_provenance
    WHEN NOT EXISTS (
        SELECT 1 FROM pool p JOIN content_source s ON s.id=p.source_id
        WHERE p.id=NEW.pool_id AND s.namespace=NEW.source_namespace AND s.kind=NEW.source_kind)
    BEGIN SELECT RAISE(ABORT,'Provenance must match source identity'); END;
    CREATE TRIGGER generalized_pool_provenance_immutable BEFORE UPDATE ON generalized_pool_provenance
    BEGIN SELECT RAISE(ABORT,'Generalized pool provenance is immutable'); END;

    CREATE TABLE source_question (
        source_id INTEGER NOT NULL REFERENCES content_source(id),
        source_question TEXT NOT NULL CHECK(length(trim(source_question))>0),
        PRIMARY KEY(source_id,source_question)
    );
    CREATE TABLE source_question_revision (
        question_id INTEGER PRIMARY KEY REFERENCES question(id),
        source_id INTEGER NOT NULL,
        source_question TEXT NOT NULL,
        source_revision TEXT NOT NULL CHECK(length(trim(source_revision))>0),
        UNIQUE(source_id,source_question,source_revision),
        UNIQUE(source_id,question_id),
        FOREIGN KEY(source_id,source_question) REFERENCES source_question(source_id,source_question)
    );
    CREATE TRIGGER source_question_owner BEFORE INSERT ON source_question_revision
    WHEN NOT EXISTS (
        SELECT 1 FROM question q JOIN pool p ON p.id=q.pool_id
        WHERE q.id=NEW.question_id AND p.source_id=NEW.source_id)
    BEGIN SELECT RAISE(ABORT,'Question revision must belong to its source'); END;
    CREATE TRIGGER source_question_revision_immutable BEFORE UPDATE ON source_question_revision
    BEGIN SELECT RAISE(ABORT,'Source question revision is immutable'); END;
    CREATE TABLE source_revision_member (
        pool_id INTEGER NOT NULL REFERENCES pool(id),
        source_id INTEGER NOT NULL,
        question_id INTEGER NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('active','deprecated','retired','archived')),
        source_reference TEXT NOT NULL CHECK(length(trim(source_reference))>0),
        PRIMARY KEY(pool_id,question_id),
        FOREIGN KEY(source_id,question_id) REFERENCES source_question_revision(source_id,question_id)
    );
    CREATE TRIGGER source_member_scope BEFORE INSERT ON source_revision_member
    WHEN NOT EXISTS (SELECT 1 FROM pool WHERE id=NEW.pool_id AND source_id=NEW.source_id)
      OR EXISTS (
        SELECT 1 FROM source_revision_member m
        JOIN source_question_revision prior ON prior.question_id=m.question_id
        JOIN source_question_revision candidate ON candidate.question_id=NEW.question_id
        WHERE m.pool_id=NEW.pool_id AND prior.source_question=candidate.source_question)
    BEGIN SELECT RAISE(ABORT,'Invalid or duplicate source revision membership'); END;
    CREATE TRIGGER source_member_immutable BEFORE UPDATE ON source_revision_member
    BEGIN SELECT RAISE(ABORT,'Source revision membership is immutable'); END;
    CREATE TABLE qualification_source (
        id INTEGER PRIMARY KEY,
        program_code TEXT NOT NULL,
        qualification_code TEXT NOT NULL,
        source_id INTEGER NOT NULL REFERENCES content_source(id),
        mode TEXT NOT NULL CHECK(mode IN ('whole','subset')),
        authority TEXT NOT NULL CHECK(authority IN ('local','provider')),
        UNIQUE(program_code,qualification_code,source_id),
        UNIQUE(id,source_id),
        FOREIGN KEY(program_code,qualification_code) REFERENCES qualification(program_code,code)
    );
    CREATE TRIGGER qualification_source_divisibility BEFORE INSERT ON qualification_source
    WHEN NEW.mode='subset' AND NOT EXISTS (
        SELECT 1 FROM content_source WHERE id=NEW.source_id AND divisible=1)
    BEGIN SELECT RAISE(ABORT,'Source is indivisible'); END;
    CREATE TRIGGER qualification_source_immutable BEFORE UPDATE ON qualification_source
    BEGIN SELECT RAISE(ABORT,'Qualification source assignment is immutable'); END;
    CREATE TABLE qualification_source_question (
        assignment_id INTEGER NOT NULL,
        source_id INTEGER NOT NULL,
        source_question TEXT NOT NULL,
        PRIMARY KEY(assignment_id,source_question),
        FOREIGN KEY(assignment_id,source_id) REFERENCES qualification_source(id,source_id),
        FOREIGN KEY(source_id,source_question) REFERENCES source_question(source_id,source_question)
    );
    CREATE TRIGGER qualification_subset_scope BEFORE INSERT ON qualification_source_question
    WHEN NOT EXISTS (SELECT 1 FROM qualification_source WHERE id=NEW.assignment_id AND mode='subset')
    BEGIN SELECT RAISE(ABORT,'Subset requires a divisible source assignment'); END;
    CREATE TABLE new_question_review (
        assignment_id INTEGER NOT NULL,
        source_id INTEGER NOT NULL,
        source_question TEXT NOT NULL,
        introduced_pool_id INTEGER NOT NULL REFERENCES pool(id),
        decision TEXT NOT NULL DEFAULT 'pending' CHECK(decision IN ('pending','include','leave-out')),
        PRIMARY KEY(assignment_id,source_question),
        FOREIGN KEY(assignment_id,source_id) REFERENCES qualification_source(id,source_id),
        FOREIGN KEY(source_id,source_question) REFERENCES source_question(source_id,source_question)
    );
    """,
    """
    CREATE TABLE program_scope_policy (
        program_code TEXT PRIMARY KEY NOT NULL REFERENCES program(code),
        multi_qualification INTEGER NOT NULL DEFAULT 0
            CHECK(multi_qualification IN (0,1))
    );
    INSERT INTO program_scope_policy(program_code,multi_qualification)
        SELECT code,code='amateur-radio' FROM program;
    CREATE TRIGGER program_default_scope AFTER INSERT ON program
    BEGIN
        INSERT INTO program_scope_policy(program_code) VALUES (NEW.code);
    END;
    CREATE TABLE active_program_preference (
        singleton INTEGER PRIMARY KEY CHECK(singleton=1),
        program_code TEXT NOT NULL REFERENCES program(code)
    );
    INSERT INTO active_program_preference VALUES (1,'amateur-radio');
    """,
    """
    CREATE TABLE exam_scope (
        session_id INTEGER PRIMARY KEY REFERENCES exam_session(id) ON DELETE CASCADE,
        program_code TEXT NOT NULL REFERENCES program(code),
        snapshot TEXT NOT NULL
    );
    CREATE TRIGGER exam_scope_immutable BEFORE UPDATE ON exam_scope
    BEGIN SELECT RAISE(ABORT,'Examination scope is immutable'); END;
    """,
    """
    DROP VIEW pool_question_membership;
    DROP TRIGGER question_source_scope;
    DROP TRIGGER shared_pool_question_scope;
    DROP TRIGGER generalized_question_owner_immutable;
    DROP TRIGGER source_question_owner;
    CREATE TABLE question_v27 (
        id INTEGER PRIMARY KEY,
        pool_id INTEGER NOT NULL REFERENCES pool(id),
        official_id TEXT NOT NULL,
        wording TEXT NOT NULL,
        correct_choice TEXT CHECK (correct_choice IN ('A','B','C','D')),
        withdrawn INTEGER NOT NULL DEFAULT 0 CHECK (withdrawn IN (0,1)),
        shuffle_safe INTEGER NOT NULL DEFAULT 1 CHECK (shuffle_safe IN (0,1)),
        figure TEXT,
        UNIQUE (pool_id, official_id),
        FOREIGN KEY (id, correct_choice) REFERENCES choice(question_id, letter)
            DEFERRABLE INITIALLY DEFERRED
    );
    INSERT INTO question_v27 SELECT * FROM question;
    DROP TABLE question;
    ALTER TABLE question_v27 RENAME TO question;
    CREATE TRIGGER question_source_scope BEFORE INSERT ON question_source_identity
    WHEN NOT EXISTS (
        SELECT 1 FROM question q JOIN pool p ON p.id=q.pool_id
        WHERE q.id=NEW.question_id AND p.program_code=NEW.program_code
          AND p.synthetic=NEW.synthetic AND p.program_code<>'amateur-radio'
    )
    BEGIN
        SELECT RAISE(ABORT,'Source identity must match the generalized owning pool');
    END;
    CREATE TRIGGER shared_pool_question_scope BEFORE INSERT ON shared_pool_question
    WHEN NOT EXISTS (
        SELECT 1 FROM pool p JOIN question_source_identity s
            ON s.program_code=p.program_code AND s.synthetic=p.synthetic
        JOIN question q ON q.id=s.question_id
        WHERE p.id=NEW.pool_id AND q.id=NEW.question_id
          AND p.id<>q.pool_id AND p.program_code<>'amateur-radio'
          AND q.withdrawn=0
    )
    BEGIN
        SELECT RAISE(ABORT,'Shared membership requires an active source identity in the same program and population type');
    END;
    CREATE TRIGGER generalized_question_owner_immutable BEFORE UPDATE OF pool_id ON question
    WHEN NEW.pool_id<>OLD.pool_id AND EXISTS (
        SELECT 1 FROM pool WHERE id IN (OLD.pool_id,NEW.pool_id)
          AND program_code IS NOT 'amateur-radio')
    BEGIN SELECT RAISE(ABORT,'Generalized question ownership is immutable'); END;
    CREATE VIEW pool_question_membership AS
        SELECT q.pool_id,q.id AS question_id
        FROM question q JOIN pool p ON p.id=q.pool_id
        WHERE p.program_code='amateur-radio' OR EXISTS (
            SELECT 1 FROM question_source_identity s WHERE s.question_id=q.id
        )
        UNION ALL
        SELECT pool_id,question_id FROM shared_pool_question;
    CREATE TRIGGER source_question_owner BEFORE INSERT ON source_question_revision
    WHEN NOT EXISTS (
        SELECT 1 FROM question q JOIN pool p ON p.id=q.pool_id
        WHERE q.id=NEW.question_id AND p.source_id=NEW.source_id)
    BEGIN SELECT RAISE(ABORT,'Question revision must belong to its source'); END;
    CREATE TABLE typed_question_content (
        question_id INTEGER PRIMARY KEY REFERENCES question(id),
        answer_kind TEXT NOT NULL CHECK(answer_kind IN ('single-choice','multiple-selection')),
        choices TEXT NOT NULL CHECK(json_valid(choices) AND json_type(choices)='array'),
        correct_ids TEXT NOT NULL CHECK(json_valid(correct_ids) AND json_type(correct_ids)='array')
    );
    CREATE TRIGGER typed_question_source_only BEFORE INSERT ON question
    WHEN NEW.correct_choice IS NULL AND NOT EXISTS (
        SELECT 1 FROM pool WHERE id=NEW.pool_id AND source_id IS NOT NULL)
    BEGIN SELECT RAISE(ABORT,'Typed questions require a source-owned pool'); END;
    CREATE TRIGGER typed_content_scope BEFORE INSERT ON typed_question_content
    WHEN NOT EXISTS (SELECT 1 FROM question WHERE id=NEW.question_id AND correct_choice IS NULL)
    BEGIN SELECT RAISE(ABORT,'Typed answer content requires a typed question'); END;
    CREATE TRIGGER typed_content_immutable BEFORE UPDATE ON typed_question_content
    BEGIN SELECT RAISE(ABORT,'Typed answer content is immutable'); END;
    CREATE TRIGGER typed_content_no_delete BEFORE DELETE ON typed_question_content
    BEGIN SELECT RAISE(ABORT,'Typed answer content is immutable'); END;
    CREATE TRIGGER typed_question_immutable BEFORE UPDATE ON question
    WHEN OLD.correct_choice IS NULL OR NEW.correct_choice IS NULL
    BEGIN SELECT RAISE(ABORT,'Typed question content is immutable'); END;
    CREATE TRIGGER typed_question_no_legacy_choice BEFORE INSERT ON choice
    WHEN EXISTS (SELECT 1 FROM question WHERE id=NEW.question_id AND correct_choice IS NULL)
    BEGIN SELECT RAISE(ABORT,'Typed question cannot have legacy choices'); END;
    """,
    """
    CREATE TABLE attempt_v28 (
        session_id INTEGER NOT NULL,
        position INTEGER NOT NULL,
        displayed_choice TEXT CHECK(displayed_choice IN ('A','B','C','D')),
        original_choice TEXT CHECK(original_choice IN ('A','B','C','D')),
        confidence TEXT NOT NULL CHECK(confidence IN ('C','R','E','G')),
        correct INTEGER NOT NULL CHECK(correct IN (0,1)),
        elapsed_seconds REAL NOT NULL CHECK(elapsed_seconds >= 0),
        answered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        timing_quality TEXT NOT NULL DEFAULT 'unknown'
            CHECK(timing_quality IN ('unknown','measured','interrupted')),
        CHECK((displayed_choice IS NULL)=(original_choice IS NULL)),
        PRIMARY KEY(session_id, position),
        FOREIGN KEY(session_id, position) REFERENCES exam_question(session_id, position)
    );
    -- Evidence replay uses rowid insertion order, not session or timestamp.
    INSERT INTO attempt_v28(rowid,session_id,position,displayed_choice,original_choice,
        confidence,correct,elapsed_seconds,answered_at,timing_quality)
        SELECT rowid,session_id,position,displayed_choice,original_choice,
        confidence,correct,elapsed_seconds,answered_at,timing_quality FROM attempt;
    DROP TABLE attempt;
    ALTER TABLE attempt_v28 RENAME TO attempt;
    CREATE TABLE typed_attempt (
        session_id INTEGER NOT NULL,
        position INTEGER NOT NULL,
        displayed_positions TEXT NOT NULL CHECK(json_valid(displayed_positions)
            AND json_type(displayed_positions)='array'),
        original_ids TEXT NOT NULL CHECK(json_valid(original_ids)
            AND json_type(original_ids)='array'),
        PRIMARY KEY(session_id,position),
        FOREIGN KEY(session_id,position) REFERENCES attempt(session_id,position) ON DELETE CASCADE
    );
    CREATE TRIGGER typed_attempt_scope BEFORE INSERT ON typed_attempt
    WHEN NOT EXISTS (SELECT 1 FROM attempt WHERE session_id=NEW.session_id
        AND position=NEW.position AND displayed_choice IS NULL AND original_choice IS NULL)
    BEGIN SELECT RAISE(ABORT,'Typed response requires typed attempt'); END;
    CREATE TRIGGER typed_attempt_immutable BEFORE UPDATE ON typed_attempt
    BEGIN SELECT RAISE(ABORT,'Typed response is immutable'); END;
    """,
    """
    CREATE TABLE practice_definition (
        id INTEGER PRIMARY KEY,
        program_code TEXT NOT NULL REFERENCES program(code),
        label TEXT NOT NULL CHECK(length(label) BETWEEN 1 AND 160),
        population_kind TEXT NOT NULL CHECK(population_kind IN ('fixed','generated')),
        question_count INTEGER NOT NULL CHECK(typeof(question_count)='integer' AND question_count BETWEEN 1 AND 10000),
        snapshot TEXT NOT NULL CHECK(length(CAST(snapshot AS BLOB))<=16777216
            AND json_valid(snapshot) AND json_type(snapshot)='object'),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TRIGGER practice_definition_immutable BEFORE UPDATE ON practice_definition
    BEGIN SELECT RAISE(ABORT,'Practice definition is immutable'); END;
    CREATE TRIGGER practice_definition_no_replace BEFORE INSERT ON practice_definition
    WHEN EXISTS (SELECT 1 FROM practice_definition WHERE id=NEW.id)
    BEGIN SELECT RAISE(ABORT,'Practice definition is immutable'); END;
    CREATE TRIGGER practice_definition_no_delete BEFORE DELETE ON practice_definition
    BEGIN SELECT RAISE(ABORT,'Practice definition is retained'); END;
    """,
    """
    CREATE TABLE practice_session (
        session_id INTEGER PRIMARY KEY REFERENCES exam_session(id) ON DELETE CASCADE,
        definition_id INTEGER NOT NULL REFERENCES practice_definition(id)
    );
    CREATE TRIGGER practice_session_new BEFORE INSERT ON practice_session
    WHEN EXISTS (SELECT 1 FROM practice_session WHERE session_id=NEW.session_id)
      OR EXISTS (SELECT 1 FROM attempt WHERE session_id=NEW.session_id)
      OR EXISTS (SELECT 1 FROM mastery_policy WHERE session_id=NEW.session_id)
      OR EXISTS (SELECT 1 FROM adaptive_exam WHERE session_id=NEW.session_id)
    BEGIN SELECT RAISE(ABORT,'Practice category requires a fresh nonadaptive session'); END;
    CREATE TRIGGER practice_session_immutable BEFORE UPDATE ON practice_session
    BEGIN SELECT RAISE(ABORT,'Practice category is immutable'); END;
    CREATE TRIGGER practice_session_no_delete BEFORE DELETE ON practice_session
    WHEN EXISTS (SELECT 1 FROM exam_question WHERE session_id=OLD.session_id)
    BEGIN SELECT RAISE(ABORT,'Practice category is retained with its population'); END;
    DROP TRIGGER typed_attempt_scope;
    DROP TRIGGER practice_session_new;
    CREATE TABLE attempt_v30 (
        session_id INTEGER NOT NULL,
        position INTEGER NOT NULL,
        displayed_choice TEXT CHECK(displayed_choice IN ('A','B','C','D')),
        original_choice TEXT CHECK(original_choice IN ('A','B','C','D')),
        confidence TEXT CHECK(confidence IN ('C','R','E','G')),
        correct INTEGER NOT NULL CHECK(correct IN (0,1)),
        elapsed_seconds REAL NOT NULL CHECK(elapsed_seconds >= 0),
        answered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        timing_quality TEXT NOT NULL DEFAULT 'unknown'
            CHECK(timing_quality IN ('unknown','measured','interrupted')),
        CHECK((displayed_choice IS NULL)=(original_choice IS NULL)),
        PRIMARY KEY(session_id, position),
        FOREIGN KEY(session_id, position) REFERENCES exam_question(session_id, position)
    );
    INSERT INTO attempt_v30(rowid,session_id,position,displayed_choice,original_choice,
        confidence,correct,elapsed_seconds,answered_at,timing_quality)
        SELECT rowid,session_id,position,displayed_choice,original_choice,
        confidence,correct,elapsed_seconds,answered_at,timing_quality FROM attempt;
    DROP TABLE attempt;
    ALTER TABLE attempt_v30 RENAME TO attempt;
    CREATE TRIGGER practice_session_new BEFORE INSERT ON practice_session
    WHEN EXISTS (SELECT 1 FROM practice_session WHERE session_id=NEW.session_id)
      OR EXISTS (SELECT 1 FROM attempt WHERE session_id=NEW.session_id)
      OR EXISTS (SELECT 1 FROM mastery_policy WHERE session_id=NEW.session_id)
      OR EXISTS (SELECT 1 FROM adaptive_exam WHERE session_id=NEW.session_id)
    BEGIN SELECT RAISE(ABORT,'Practice category requires a fresh nonadaptive session'); END;
    CREATE TRIGGER typed_attempt_scope BEFORE INSERT ON typed_attempt
    WHEN NOT EXISTS (SELECT 1 FROM attempt WHERE session_id=NEW.session_id
        AND position=NEW.position AND displayed_choice IS NULL AND original_choice IS NULL)
    BEGIN SELECT RAISE(ABORT,'Typed response requires typed attempt'); END;
    CREATE TRIGGER attempt_confidence_category BEFORE INSERT ON attempt
    WHEN (NEW.confidence IS NULL) <> EXISTS (
        SELECT 1 FROM practice_session WHERE session_id=NEW.session_id)
    BEGIN SELECT RAISE(ABORT,'Attempt confidence must match examination category'); END;
    CREATE TRIGGER attempt_confidence_category_update BEFORE UPDATE OF confidence,session_id ON attempt
    WHEN (NEW.confidence IS NULL) <> EXISTS (
        SELECT 1 FROM practice_session WHERE session_id=NEW.session_id)
    BEGIN SELECT RAISE(ABORT,'Attempt confidence must match examination category'); END;
    CREATE TRIGGER practice_no_mastery_policy BEFORE INSERT ON mastery_policy
    WHEN EXISTS (SELECT 1 FROM practice_session WHERE session_id=NEW.session_id)
    BEGIN SELECT RAISE(ABORT,'Practice cannot configure Learning mastery'); END;
    CREATE TRIGGER practice_no_adaptive_exam BEFORE INSERT ON adaptive_exam
    WHEN EXISTS (SELECT 1 FROM practice_session WHERE session_id=NEW.session_id)
    BEGIN SELECT RAISE(ABORT,'Practice cannot schedule adaptive Learning'); END;
    CREATE TRIGGER practice_no_mastery_event BEFORE INSERT ON mastery_event
    WHEN EXISTS (SELECT 1 FROM practice_session WHERE session_id=NEW.session_id)
    BEGIN SELECT RAISE(ABORT,'Practice cannot create Learning mastery events'); END;
    CREATE TRIGGER practice_no_instruction BEFORE INSERT ON instructional_access
    WHEN EXISTS (SELECT 1 FROM practice_session WHERE session_id=NEW.session_id)
    BEGIN SELECT RAISE(ABORT,'Practice has no Learning instruction access'); END;
    """,
    """
    CREATE TABLE practice_launch (
        session_id INTEGER PRIMARY KEY REFERENCES practice_session(session_id) ON DELETE CASCADE,
        shuffle_questions INTEGER NOT NULL CHECK(shuffle_questions IN (0,1)),
        shuffle_answers INTEGER NOT NULL CHECK(shuffle_answers IN (0,1)),
        time_limit_seconds INTEGER CHECK(time_limit_seconds IS NULL OR
            (typeof(time_limit_seconds)='integer' AND time_limit_seconds BETWEEN 1 AND 86400)),
        started_at REAL NOT NULL CHECK(started_at>=0 AND started_at<253402300800)
    );
    INSERT INTO practice_launch(session_id,shuffle_questions,shuffle_answers,time_limit_seconds,started_at)
        SELECT p.session_id,json_extract(d.snapshot,'$.shuffle_questions'),
            json_extract(d.snapshot,'$.shuffle_answers'),NULL,
            CAST(strftime('%s',s.created_at) AS REAL)
        FROM practice_session p JOIN practice_definition d ON d.id=p.definition_id
        JOIN exam_session s ON s.id=p.session_id;
    CREATE TRIGGER practice_launch_immutable BEFORE UPDATE ON practice_launch
    BEGIN SELECT RAISE(ABORT,'Practice launch settings are immutable'); END;
    CREATE TRIGGER practice_launch_no_replace BEFORE INSERT ON practice_launch
    WHEN EXISTS(SELECT 1 FROM practice_launch WHERE session_id=NEW.session_id)
    BEGIN SELECT RAISE(ABORT,'Practice launch settings are immutable'); END;
    CREATE TRIGGER practice_launch_no_delete BEFORE DELETE ON practice_launch
    WHEN EXISTS(SELECT 1 FROM exam_question WHERE session_id=OLD.session_id)
    BEGIN SELECT RAISE(ABORT,'Practice launch settings are retained with population'); END;
    """,
)

# SQLite requires disabling FK enforcement outside the transaction to rebuild
# a referenced parent table. Verify every resulting reference before commit.
POOL_REBUILD_SCHEMA = 23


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
        rebuild = (version < POOL_REBUILD_SCHEMA <= target or version < 24 <= target
                   or version < 27 <= target or version < 28 <= target or version < 30 <= target)
        try:
            if rebuild:
                db.execute("PRAGMA foreign_keys = OFF")
            db.executescript("BEGIN IMMEDIATE;\n" +
                             "\n".join(MIGRATIONS[version:]) +
                             f"\nPRAGMA user_version = {target};")
            if rebuild and db.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise sqlite3.IntegrityError("Foreign key check failed during schema migration")
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            if rebuild:
                db.execute("PRAGMA foreign_keys = ON")
        return list(range(version + 1, target + 1))
