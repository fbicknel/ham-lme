"""Read-only administrative inventory; source and learner identities stay separate."""
from contextlib import closing
from dataclasses import asdict
from datetime import date
from . import catalog
from .database import connect
from .program_scope import program_scope


def programs(path):
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        return [dict(asdict(p),multi_qualification=program_scope(db,p.code).multi_qualification,
                     qualifications=[asdict(q) for q in catalog.qualifications(db,p.code)])
                for p in catalog.programs(db)]


def _source_rows(db, source_id=None):
    return [dict(r) for r in db.execute("""
        SELECT s.id,s.namespace,s.kind,s.divisible,s.radio_class,
            (SELECT count(*) FROM pool p WHERE p.source_id=s.id OR
             (s.radio_class IS NOT NULL AND p.program_code='amateur-radio'
              AND p.license_class=s.radio_class AND p.synthetic=s.synthetic)) AS publications,
            (SELECT count(*) FROM qualification_source a WHERE a.source_id=s.id) AS assignments
        FROM content_source s WHERE (? IS NULL OR s.id=?)
        ORDER BY s.namespace,s.kind,s.id
    """,(source_id,source_id))]


def sources(path):
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        return _source_rows(db)


def source_details(path,source_id,*,as_of=None):
    """Retained publications, assignments and current selectable subset."""
    if type(source_id) is not int:
        raise ValueError("Expected source ID")
    day = date.fromisoformat(as_of).isoformat() if as_of is not None else date.today().isoformat()
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        rows = _source_rows(db,source_id)
        if not rows:
            raise ValueError("Unknown source")
        result=rows[0]
        publications=[dict(r) for r in db.execute("""
            SELECT p.id,p.revision,p.effective_from,p.effective_to,p.source,
              coalesce(g.source_checksum,v.source_checksum) AS source_checksum,
              coalesce(g.installed_at,v.installed_at) AS installed_at
            FROM pool p JOIN content_source s ON s.id=?
            LEFT JOIN generalized_pool_provenance g ON g.pool_id=p.id
            LEFT JOIN pool_provenance v ON v.pool_id=p.id
            WHERE p.source_id=s.id OR (s.radio_class IS NOT NULL AND p.program_code='amateur-radio'
              AND p.license_class=s.radio_class AND p.synthetic=s.synthetic)
            ORDER BY p.effective_from DESC,p.id DESC
        """,(source_id,))]
        current = next((p for p in publications if p["effective_from"]<=day
                        and (result["radio_class"] is None or p["effective_to"]>=day)),None)
        if current is not None and current["effective_to"]<day:
            current=None
        assignments=[dict(r) for r in db.execute("""
            SELECT id,program_code,qualification_code,mode,authority
            FROM qualification_source WHERE source_id=? ORDER BY program_code,qualification_code
        """,(source_id,))]
        for a in assignments:
            a["selected_identities"]=[r[0] for r in db.execute("""
                SELECT source_question FROM qualification_source_question WHERE assignment_id=?
                ORDER BY source_question
            """,(a["id"],))] if a["mode"]=="subset" else None
        choices=[]
        if current is not None and result["divisible"]:
            choices=[dict(r) for r in db.execute("""
                SELECT r.source_question,r.source_revision,m.status,q.wording
                FROM source_revision_member m JOIN source_question_revision r ON r.question_id=m.question_id
                JOIN question q ON q.id=m.question_id
                WHERE m.pool_id=? AND m.status IN ('active','deprecated') AND q.withdrawn=0
                ORDER BY r.source_question
            """,(current["id"],))]
        return dict(result,as_of=day,current_publication=current,publication_history=publications,
                    qualification_assignments=assignments,selectable_questions=choices)
