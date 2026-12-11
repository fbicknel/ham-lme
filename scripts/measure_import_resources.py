#!/usr/bin/env python3
"""Isolated Linux resource probe for generalized CSV acquisition.

Run each scenario in its own process to measure peak RSS independently.
The address-space ceiling is a probe safeguard, not an application guarantee.
"""
import argparse
from contextlib import closing
import csv
import json
from pathlib import Path
import resource
import tempfile
import time

from ham_lme import admin_acquisition as acquire, source_limits as limits
from ham_lme.csv_adapter import CSVMetadata, REQUIRED
from ham_lme.database import connect, migrate

MIB=1024*1024


def measure(label,fn):
    start=time.monotonic()
    result=fn()
    print(json.dumps({"phase":label,"elapsed_seconds":round(time.monotonic()-start,3),
        "process_peak_rss_mib":round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,2)}),flush=True)
    return result


def fixture(path,scenario):
    if scenario=="population":
        count,choices,text=limits.MAX_QUESTIONS,limits.MAX_ROWS//limits.MAX_QUESTIONS,"Question?"
    else:
        # Repeated long wording approaches the document cap without exceeding it.
        count,choices,text=1000,2,"x"*32768
    with path.open("w",encoding="utf-8",newline="") as stream:
        writer=csv.writer(stream)
        writer.writerow(REQUIRED)
        for i in range(count):
            for n in range(choices):
                writer.writerow((f"q{i}","1",text,"single-choice",str(n),"Answer "+str(n),"true" if n==0 else "false"))
    size=path.stat().st_size
    assert size<=limits.MAX_SOURCE_BYTES
    if scenario=="text":
        assert size>=0.97*limits.MAX_SOURCE_BYTES
    print(json.dumps({"scenario":scenario,"document_bytes":size,"questions":count,
                      "choice_rows":count*choices}),flush=True)
    return count


def run(scenario):
    # Bound the test process even on a runner with excessive available memory.
    resource.setrlimit(resource.RLIMIT_AS,(1536*MIB,1536*MIB))
    with tempfile.TemporaryDirectory(prefix="ham-lme-resource-") as directory:
        root=Path(directory)
        db=root/"probe.db"
        doc=root/"input.csv"
        migrate(db)
        count=measure("fixture",lambda:fixture(doc,scenario))
        metadata=CSVMetadata("resource-probe","1",effective_from="2020-01-01")
        report=measure("stage",lambda:acquire.stage_csv_local(db,doc,metadata))
        assert len(report["added"])==count
        candidate=acquire.candidate_path(db,"csv")
        print(json.dumps({"candidate_bytes":candidate.stat().st_size}),flush=True)
        saved,digest=measure("review",lambda:acquire.reviewed(db,"csv"))
        assert saved==report
        measure("install",lambda:acquire.commit(db,"csv",expected=digest))
        with closing(connect(db)) as connection:
            assert connection.execute("SELECT count(*) FROM typed_question_content").fetchone()[0]==count
            assert not connection.execute("PRAGMA foreign_key_check").fetchall()
            assert connection.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert not candidate.exists()
        print(json.dumps({"result":"passed","database_bytes":db.stat().st_size}),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("scenario",choices=("population","text"))
    run(parser.parse_args().scenario)
