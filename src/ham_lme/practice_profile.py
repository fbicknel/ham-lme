"""Administrator-recorded source quotas, not verified provider endorsement."""
from contextlib import closing
from datetime import date

from .catalog import eligible_memberships
from .database import connect
from .source_limits import check_text

MAX_SOURCES=128


def normalize(quotas,reference):
    if not isinstance(quotas,(tuple,list)) or not 1<=len(quotas)<=MAX_SOURCES:
        raise ValueError("Invalid profile source quotas")
    check_text(reference,"profile reference",identifier=True)
    seen=set()
    result=[]
    for pair in quotas:
        if not isinstance(pair,(tuple,list)) or len(pair)!=2:
            raise ValueError("Invalid profile source quota")
        source,count=pair
        if type(source) is not int or not 0<source<=2**63-1 or type(count) is not int or not 1<=count<=10000:
            raise ValueError("Invalid profile source quota")
        if source in seen:
            raise ValueError("Duplicate profile source")
        seen.add(source)
        result.append((source,count))
    if sum(n for _,n in result)>10000:
        raise ValueError("Profile question count exceeds limit")
    return {"reference":reference,"source_quotas":[list(p) for p in sorted(result)]}


def _buckets(db,program,qualification,day,synthetic):
    """Current effective source/assignment intersection; never weight by mastery."""
    eligible=set(eligible_memberships(db,program,(qualification,),as_of=day,
                                     synthetic=synthetic)[qualification])
    buckets={}
    for s in db.execute("""SELECT s.*,a.mode,a.id AS assignment_id
        FROM content_source s LEFT JOIN qualification_source a
          ON a.source_id=s.id AND a.program_code=? AND a.qualification_code=?
        WHERE s.synthetic=? AND (a.id IS NOT NULL OR (?='amateur-radio' AND s.radio_class=?))
        ORDER BY s.id""",(program,qualification,int(synthetic),program,qualification)):
        if s["radio_class"] is not None:
            p=db.execute("""SELECT id,revision FROM pool
                WHERE program_code='amateur-radio' AND license_class=? AND synthetic=?
                AND effective_from<=? AND effective_to>=?
                ORDER BY effective_from DESC,id DESC LIMIT 1""",
                (s["radio_class"],int(synthetic),day,day)).fetchone()
            if p is None:
                continue
            ids={q[0] for q in db.execute("SELECT id FROM question WHERE pool_id=? AND withdrawn=0",(p["id"],))}
        else:
            p=db.execute("""SELECT id,revision,effective_to FROM pool
                WHERE source_id=? AND effective_from<=?
                ORDER BY effective_from DESC,id DESC LIMIT 1""",(s["id"],day)).fetchone()
            if p is None or p["effective_to"]<day:
                continue
            ids={q[0] for q in db.execute("""SELECT m.question_id FROM source_revision_member m
                JOIN source_question_revision r ON r.question_id=m.question_id
                JOIN question q ON q.id=m.question_id
                WHERE m.pool_id=? AND m.status IN ('active','deprecated') AND q.withdrawn=0
                AND (?='whole' OR EXISTS(SELECT 1 FROM qualification_source_question x
                    WHERE x.assignment_id=? AND x.source_question=r.source_question))""",
                (p["id"],s["mode"],s["assignment_id"]))}
        ids=sorted(ids & eligible)
        if ids:
            buckets[s["id"]]={"source_id":s["id"],"namespace":s["namespace"],
                "kind":s["kind"],"publication_id":p["id"],"revision":p["revision"],"ids":ids}
    return buckets


def available(path,program,qualification,*,synthetic=False):
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        return [{**{k:v for k,v in b.items() if k!="ids"},"available":len(b["ids"])}
                for b in _buckets(db,program,qualification,date.today().isoformat(),synthetic).values()]


def resolve(db,program,codes,day,synthetic,profile):
    if len(codes)!=1:
        raise ValueError("Source profile requires exactly one qualification")
    validated=normalize(profile["source_quotas"],profile["reference"])
    buckets=_buckets(db,program,codes[0],day,synthetic)
    selected=[]
    seen=set()
    for source,count in validated["source_quotas"]:
        bucket=buckets.get(source)
        if bucket is None or len(bucket["ids"])<count:
            raise ValueError(f"Cannot satisfy profile quota for source #{source}")
        if seen.intersection(bucket["ids"]):
            raise ValueError("Profile sources overlap; distinct quota allocation required")
        seen.update(bucket["ids"])
        selected.append((bucket,count))
    return selected


def sample(buckets,rng):
    chosen=[]
    provenance=[]
    for bucket,count in buckets:
        ids=rng.sample(bucket["ids"],count)
        chosen.extend(ids)
        provenance.append({**{k:v for k,v in bucket.items() if k!="ids"},"count":count,
                           "selected_ids":sorted(ids)})
    return chosen,provenance
