# Administrative source acquisition

Administration > Sources > Acquire and review sources offers built-in NCVEC DOCX acquisition, local CSV and administrator-configured HTTPS CSV ingestion, review, install and discard. The two independent staging contracts retain separate database-adjacent files: the existing `.candidate.json` (NCVEC), and `.source-candidate.json` (generic CSV). At most one pending candidate of each kind per database. A pending candidate must be reviewed, installed or discarded before another is staged of that kind. Refreshing the NCVEC download cache cannot replace the pending candidate. Existing `ham-lme pool` commands retain their historical behavior.

Acquisition never installs. The staged candidate holds the original bytes, metadata, proposed changes and provenance. Review displays the saved report without network access; installation revalidates the installed baseline and report transactionally. Terminal install/discard shows the report first and asks for confirmation (default Cancel), checking the reviewed candidate digest. CLI commit/discard is explicit, with no interactive confirmation. Candidates are local private working files, not signed packages or a concurrent multi-user service. Do not edit them. Baseline changes can require discarding and restaging. An invalid/corrupted candidate is retained for diagnosis rather than silently deleted; an administrator can remove the identified private file manually after inspection. Source assignment follows acquisition; the UI/CLI import does not implicitly assign to the active program.

## CSV choice-import adapter

This is one narrow ingestion adapter, not a public Test Foundry exchange profile, not QTI conformance, and not an assertion of provider authorization. Use UTF-8 CSV (optional BOM), one row per choice. Required header columns (order may vary):

```csv
question_id,question_revision,wording,answer_kind,choice_id,choice_text,correct
q1,1,Is two plus two four?,single-choice,yes,Yes,true
q1,1,Is two plus two four?,single-choice,no,No,false
q2,1,Select the even numbers,multiple-selection,a,2,true
q2,1,Select the even numbers,multiple-selection,b,3,false
q2,1,Select the even numbers,multiple-selection,c,4,true
```

Repeat identical question metadata on each row. Stable question IDs and revision IDs are required; do not generate identity by wording similarity. Choice IDs must be unique within each question. Preserve original source ordering; multiple-selection correct sets are exact match. Optional columns: `source_reference` (defaults to CSV question ID), `shuffle_safe` (true/false, defaults false), `status` (active/deprecated/retired/archived, defaults active). Boolean tokens are lowercase true/false. Surrounding spaces and tabs in headers, Boolean values, answer_kind and status are ignored; stable IDs and question/choice text are never trimmed. Leading or trailing whitespace in a stable question, question revision, or choice ID is rejected with a line and column diagnostic; internal spaces remain literal. Only ASCII spaces and tabs in control fields are ignored, not nonbreaking spaces or embedded newlines. Header errors identify missing, unexpected and duplicate columns. Row errors include the physical line number (the end of a multiline record), and question-validation errors identify the question and first record. Exact original source bytes and their checksum are retained. Quote text containing commas or line breaks normally. Explicit namespace and publication revision are supplied separately. Kind defaults to practice; official is an administrator assertion and not a certification claim. Divisibility defaults to false and is immutable for a source. Effective start defaults to install date, end to no expiry. Use explicit dates for reproducible staging across midnight. Remote transport is HTTPS, bounded to 64 MiB and same-origin redirects; local CSV input has the same byte limit. Remote configuration is supplied per acquisition, not persistently scheduled.

```sh
ham-lme admin source known
ham-lme admin source stage-known ncvec:T
ham-lme admin source review ncvec
ham-lme admin source commit ncvec
ham-lme admin source stage-local questions.csv --namespace local-math --revision 1 --divisible
ham-lme admin source review csv
ham-lme admin source commit csv
ham-lme admin source list
ham-lme admin source stage-remote https://provider.example/questions.csv --namespace local-math --revision 2 --divisible
ham-lme admin source candidates
ham-lme admin source discard csv
```

Acquisition and administration are local trusted operations. Use only authorized sources. No public interoperability claim; QTI evaluation precedes any public exchange profile.

Terminal review opens a concise staged-candidate overview, with detailed changes and complete saved report accessible through Enter. For installation or discard, select Continue in the detail selector, then explicitly confirm; Escape from the overview or details selector cancels the mutation. CLI report output is unchanged.

## Choosing an import document

Local and remote CSV acquisition begin with an explanation of the expected document and a revisitable **CSV format and example** help page. Local import offers **Browse for CSV file** (Zenity on GNOME, KDialog on KDE when installed), **Browse in terminal**, or manual path entry. The desktop chooser is optional, uses the installed system dialog and filters CSV documents. If unavailable or an unexpected exit occurs, the application offers its searchable terminal directory browser, including on SSH/headless hosts. Cancellation (including exit status 1 from the native chooser) returns to document selection without staging; the explicit terminal browser remains available if the desktop dialog fails. No new Python package or mandatory desktop dependency. On Linux desktops without either chooser, install the appropriate distribution package (e.g. zenity or kdialog) if desired. The terminal browser remains available without either package. CLI acquisition is unchanged.

Generate a complete four-question sample document with `ham-lme admin source example > math.csv`. It does not require a database. See [non-radio Learning demonstration](non-radio-demo.md) for the full isolated walkthrough.

## Defensive import boundaries

Generalized local acquisition reads only regular files, checks the opened descriptor, rejects database/candidate aliases (including hardlinks), and reads at most 64 MiB. Explicitly selected symlinks resolve to their target; the local account and containing directories are trusted. CSV parsing and normalized installation impose initial defensive bounds: 20,000 questions, 200,000 records/choice rows, 128 choices per question, 512 characters per stable identifier and 32,768 characters per human-readable field. CSV also caps physical lines at 512 Ki characters and 400,000 physical lines. These are engineering limits, not exchange-format specifications. CSV diagnostics retain line/field context. Terminal controls, unsafe Unicode formatting characters and surrogates are rejected before installation; ordinary Unicode, punctuation, tabs and quoted LF/CRLF prose and natural-language joiners remain literal. No rewriting of question or choice text; original bytes and checksums are retained. Existing installed content is not retroactively rewritten. These caps do not constitute an independently measured memory/CPU ceiling.

## Candidate integrity and concurrent operations

Both candidate backends read one bounded regular-file snapshot per review or mutation. The interactive digest is computed from exactly the bytes parsed; install never rereads a different candidate for its payload. Envelopes are limited to 256 MiB, individual raw documents to 64 MiB. Candidates are single-link regular files owned by the local user; no final-component symlinks. New files are published atomically without replacement at mode 0600. Cooperating writers use a persistent sibling .lock file (mode 0600); a busy lock produces a retryable error. Do not delete lock files while operations may run. Detected changes before commit roll back; detected replacement after commit is retained with a cleanup warning rather than reporting installation failure. Candidate and database directories must remain trusted; this is not a sandbox against arbitrary concurrent same-user writes, path-component replacement, or a malicious administrator. Digests are not signatures. CLI mutations without a supplied interactive digest explicitly act on the candidate present at invocation. Legacy pool pull --force and pull --commit now require resolving any existing pending candidate first; force refreshes downloads only, not an outstanding review. Invalid files are retained for manual diagnosis.

CSV reads UTF-8 incrementally with bounded physical lines. Aggregate normalized text (including per-question identities, wording, choices, answer keys and references) is capped at 256 KiB per question and 64 MiB per source, measured in UTF-8 bytes, independently of the source document size. Diagnostic excerpts are bounded. The limits are defensive local engineering defaults. The developer-only resource probe can be run with `python scripts/measure_import_resources.py population` or `python scripts/measure_import_resources.py text` from an installed development checkout on Linux; each prints elapsed time and peak RSS through the acquisition pipeline.
