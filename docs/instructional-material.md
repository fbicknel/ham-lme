# Instructional material design

Status: agreed direction; detailed contracts and review policies remain open. Phase IIb establishes local capabilities; Phase III generalizes them; Phase IV establishes public collaboration.

## Phase IIb: Content foundation

Separate generation from consumption. Learners can use imported content offline without an AI account or API key. Export complete questions, correct answers, distractors, figures and source revision identifiers. Preprocess using existing classifications, keywords/formulas, semantic similarity and AI classification to group related concepts. Allow many-to-many question/material associations and human correction of grouping. Generate shared concept lessons rather than duplicate explanations for each question. Use provider-neutral exchange contracts before considering Python, REST or MCP interfaces.

Maintain independently revisioned instructional articles, stable identifiers, question associations, source fingerprints, provenance, licensing, references and review status. Preserve official questions unchanged when adding instruction. Phase IIb supports instructional editing and associations to existing official question revisions without question authoring. Question CRUD, custom pools, question provenance/review distinctions and effects of question edits on learning history are deferred to early Phase III.

### Exchange packages

Define versioned database-independent ZIP packages: Question Pool Package (QPP) for export of existing questions and figures; Instructional Material Package (IMP) for articles, associations, provenance and review status. Markdown articles and YAML manifests are proposed, not fixed. Include source revisions and fingerprints; validate references, schema, archive paths, sizes and integrity before transactional import. Export must exclude private learner history. Support local review and correction. Phase IV adds Review Work Packages (RWP) combining questions and materials for distributed offline review and return of findings or proposed changes.

### Instructional access

When instructional content becomes available, provide access to material explaining the concepts underlying a question, both before and after answering it.

Proposed keyboard assignments:

- Ctrl-R: Read instructional material for the active question.
- Ctrl-T: Read instructional material for the most recently evaluated question.
- Esc: Dismiss instructional material and restore the previous display.

Present instructional material in the evaluation pane, subject to further interface design.

### Confidence and mastery implications

Preserve ordinary CREG confidence entry. Do not introduce an additional confidence code for instruction-assisted responses.

Record pre-answer and post-answer instructional access independently against the relevant question presentation.

Pre-answer instructional access irrevocably makes that presentation nonqualifying for mastery, with the same mastery consequences as a G response, regardless of the confidence actually reported.

Post-answer instructional access must not alter the recorded answer, confidence or mastery transition.

Preserve both forms of instructional access in the learner's history to support future analysis of instructional effectiveness and subsequent independent performance.

### Outstanding design decisions

Resolve exact keyboard assignments, content provenance, storage schema, instructional presentation and implementation scheduling before development.

## Review and quality assurance

AI output is fallible. Automated validation and independent AI checks can assist but never substitute for human approval. Review technical accuracy, calculations, coverage of associated questions, pedagogy, currency, references and redistribution rights. Track draft, validated, reviewed, approved, disputed and superseded states; approval applies to a specific revision. Substantive edits require renewed review. Retain attribution, dates, history and references. Local reviewers should see articles alongside associated questions, distractors, answers and figures. Recruit small pilot groups from clubs, VEs, instructors and technical specialists during IIb if feasible.

## Phase IV: Distributed collaboration

Provide user-friendly offline review packages and a browser-based volunteer website using compatible exchange specifications. Separate flagging from correction: volunteers may flag without fixing, adopt flagged work, propose corrections, independently review and approve. Corrections return to review; published material may be flagged again and must not bypass approval. Preserve reports and resolution history. Support technical errors, incomplete coverage, incorrect associations, ambiguity, outdated information, missing citations, copyright concerns and figure errors. Consider separate content repositories and GitHub-based collaboration.

Define contributor, reviewer, corrector, approver, moderator and administrator permissions; avoid sole self-approval of substantive changes. Address authentication, abuse prevention, audit trails, rollback, contributor agreements, licensing, moderation, dispute resolution, secure imports, publication and withdrawal. Keep private learner data separate from public content. Determine reviewer qualifications, approval thresholds, treatment of unreviewed/disputed material and hosting/governance before public launch.


### Phase IIb acceptance: official pool updates

Reconcile instructional associations against new official pool revisions. Match unchanged question content using fingerprints covering wording, answers, correct answer and figure content, independently of official identifier. Carry forward unambiguous identical matches; flag changed or ambiguous matches for association-specific review. Preserve historical associations and never silently transfer approval to changed question content. Withdrawn questions retain historical links; new questions have no association by default. Article review and association review are distinct. This reconciliation is required before Phase IIb acceptance.

Local article review decisions are append-only and revision-specific. A new revision starts as draft. Local reviewer names are self-reported, not authenticated; public approval authority and separation of duties are deferred to Phase IV.


### Initial local exchange contract

`ham-lme instruction export-questions questions.json` exports the current official repertoire with wording, choices, correct answer, figure identifier and SHA-256 content fingerprint (including figure bytes in the hash). Figure images are not embedded in this initial JSON format. `ham-lme instruction import lesson.json` imports one new draft article; `ham-lme instruction list` lists latest articles. Version 1 JSON fields: version (integer 1), title, body (Markdown text), provenance, license, references (array of strings), questions (nonempty array of objects containing license_class, revision, official_id, fingerprint copied from export). No learner data is exported. Imports require exact matching local question content and reject ambiguous or withdrawn references. This is a minimal local exchange format, not the full proposed ZIP QPP/IMP standard. Repeated imports create separate draft articles; portable article revision identity and multi-article packages remain future work.


### Instruction-assisted timing evidence

Pre-answer instructional access is persisted independently of reported CREG confidence.
Answers remain scored for correctness, but cannot qualify for mastery or retention.
Their elapsed response time is marked interrupted rather than measured,
so reading time cannot distort difficulty and retention timing summaries.
Post-answer access leaves earned mastery and timing unchanged.


### Local association review

Run `ham-lme instruction pending-reviews` to list unresolved changed, ambiguous
and missing associations as JSON. Inspect the article and destination question
before deciding. Use `ham-lme instruction resolve-association REVISION_ID OLD_QUESTION_ID POOL_ID --target QUESTION_ID --reviewer NAME --notes NOTES`
to explicitly associate an active destination question, or replace
`--target QUESTION_ID` with `--reject` to decline. Decisions are recorded
once per reconciliation entry; historical links and article review status
remain unchanged. Withdrawn questions retain historical links only.

Unresolved associations are reconsidered at the next successive pool installation.
Even if the original content reappears, an unresolved association requires explicit
review in the new destination pool. Rejected associations do not propagate;
accepted associations follow the accepted target. Earlier review entries remain
available for historical decisions; resolving one does not resolve later entries.

Automatic carry-forward requires a unique active content fingerprint in both
the source and destination pools. Duplicate source content requires association
review even when the destination has only one matching question.

### Installation ordering limitation

Once official instructional associations exist for a class, installing a new
revision with an earlier effective start than an installed revision is rejected
transactionally. Identical reinstalls remain no-ops. Historical insertion with
review-chain reconstruction is deferred; equal effective dates retain installation
order. This avoids silently bypassing review decisions.
