# Interactive Examination Selector

Phase IIa-05a provides reusable selection controls. The controls accept arbitrary
string identifiers, labels and optional searchable detail; they do not import
the examination engine or assume amateur radio license classes.

Single selection returns an identifier. Multiple selection returns identifiers
in original item order, including selections hidden by a search. Escape cancels
the selection. Search is incremental and case-insensitive; Enter finishes
search entry, Escape restores the preceding filter. Outside search, j/k and
arrows navigate, Page Up/Down scroll, Space toggles, a selects visible items
and A clears visible items. Enter accepts the selection.

Phase IIa-05b will connect the main menu, new examination, resume and review
to the existing amateur radio adapter. Phase IIa-05c adds management.
Bare ham-lme and ham-lme menu will launch the same interface when integrated.

Phase III will generalize examination programs, qualifications and arbitrarily
nested subject classifications. CISSP domains are subject classifications,
not distinct qualifications. Study selections and formal examination weighting
or passing rules are separate concerns. The selector must not implement
qualification-specific policy. No database migration is needed for 05a.

## 05b workflow

Run `ham-lme` or `ham-lme menu` after initialization. New examination uses a sequence of prompts for name, mode, count, pools and options, then confirmation. Resume and review filter retained examinations by completion status; archived examinations are excluded. Review offers the entire population or outstanding questions. After an examination exits, the selector reopens. Management is deferred to 05c. Explicit CLI subcommands retain their defaults.

## 05c management

Manage examinations lists active and archived records. Select a record to rename, archive, restore or permanently delete it. An empty name clears the name. Permanent deletion requires typing the exact confirmation `DELETE <ID>`; cancellation or any other input leaves the record intact. Existing session APIs perform the database changes, including mastery reconciliation on deletion. The menu refreshes after each operation.
