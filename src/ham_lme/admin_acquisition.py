"""Administrator staging facade over independent candidate contracts."""
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from . import pool_stage, source_registry, source_stage
from .csv_adapter import CSVMetadata
from .paths import cache_dir

KINDS=("ncvec","csv")


def candidate_path(path,kind):
    if kind not in KINDS:
        raise ValueError("Unknown candidate kind")
    path=Path(path)
    suffix=".candidate.json" if kind=="ncvec" else ".source-candidate.json"
    candidate=path.with_suffix(path.suffix+suffix)
    if candidate.is_symlink() or candidate.resolve()==path.resolve():
        raise ValueError("Unsafe candidate path")
    if candidate.exists() and (not candidate.is_file() or candidate.stat().st_nlink!=1):
        raise ValueError("Unsafe candidate file")
    return candidate


def candidates(path):
    return {kind: str(candidate_path(path,kind)) for kind in KINDS
            if candidate_path(path,kind).exists()}


def known_sources():
    return [asdict(s) for s in source_registry.known_sources()]


def _empty(path,kind):
    candidate=candidate_path(path,kind)
    if candidate.exists():
        raise FileExistsError("Candidate exists; review, install or discard it first")
    return candidate


def stage_known(path,namespace,*,cache=None,force=False):
    candidate=_empty(path,"ncvec")
    return source_registry.stage_known(path,candidate,cache if cache is not None else cache_dir(),
                                       namespace,force=force)


def stage_csv_local(path,document,metadata,*,assignments=()):
    candidate=_empty(path,"csv")
    if not isinstance(metadata,CSVMetadata):
        raise ValueError("Expected CSV import metadata")
    document=Path(document).resolve()
    if document==Path(path).resolve() or document==candidate.resolve():
        raise ValueError("Source document cannot be the database or candidate")
    with document.open("rb") as f:
        raw=f.read(source_registry.MAX_SOURCE_BYTES+1)
    if not raw or len(raw)>source_registry.MAX_SOURCE_BYTES:
        raise ValueError("Empty or oversized source document")
    return source_stage.stage(path,candidate,metadata(raw,document.as_uri()),raw,assignments=assignments)


def stage_csv_remote(path,url,metadata,*,assignments=(),opener=None):
    candidate=_empty(path,"csv")
    if not isinstance(metadata,CSVMetadata):
        raise ValueError("Expected CSV import metadata")
    config=source_registry.RemoteSource(metadata.namespace,"csv-choice",url)
    return source_registry.stage_remote(path,candidate,config,{"csv-choice":metadata},
                                        assignments=assignments,opener=opener)


def _backend(kind):
    if kind=="ncvec":
        return pool_stage
    if kind=="csv":
        return source_stage
    raise ValueError("Unknown candidate kind")


def review(path,kind):
    return _backend(kind).review(candidate_path(path,kind))


def reviewed(path,kind):
    """Return report and exact local candidate digest for interactive confirmation."""
    candidate=candidate_path(path,kind)
    before=sha256(candidate.read_bytes()).hexdigest()
    report=review(path,kind)
    if sha256(candidate.read_bytes()).hexdigest()!=before:
        raise ValueError("Candidate changed during review")
    return report,before


def _check(path,kind,expected):
    candidate=candidate_path(path,kind)
    if expected is not None and sha256(candidate.read_bytes()).hexdigest()!=expected:
        raise ValueError("Candidate changed since review; review it again")
    _backend(kind).review(candidate)
    return candidate


def commit(path,kind,*,expected=None):
    candidate=_check(path,kind,expected)
    result=_backend(kind).commit(path,candidate)
    return {"installed":result if isinstance(result,list) else [result]}


def discard(path,kind,*,expected=None):
    candidate=_check(path,kind,expected)
    _backend(kind).discard(candidate)
    return {"discarded":kind}
