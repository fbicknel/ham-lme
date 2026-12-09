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

Run `ham-lme` or `ham-lme menu` after initialization. New examination displays name, mode, count, pools and options together in one form. Tab/Shift-Tab or Up/Down moves focus; Enter advances to the next field. Space toggles checkboxes; Left/Right changes choices. Backspace edits text and Ctrl-U clears it. At the action row, Left/Right selects Start, Save or Cancel; Enter activates the selected action. Escape cancels. Start creates and enters an examination; Save creates it and returns to the menu; Cancel creates nothing. Invalid counts or empty pool selections keep the form open. Forms and single-line text prompts use the saved palette and centered borders; relaxed spacing fits when space permits. Small terminals fall back to compact presentation and forms scroll to the focused field. Long focused text shows the newest characters without changing the stored value. Ctrl-Q uses the same palette for its confirmation dialog; declining preserves unfinished input. Presentation options are retained for interactive Resume. Resume and review filter retained examinations by completion status; archived examinations are excluded. Review offers the entire population or outstanding questions. After an examination exits, the selector reopens. Management is available as described below. Explicit CLI subcommands retain their defaults.

## 05c management

Manage examinations lists active and archived records. Select a record to rename, archive, restore or permanently delete it. An empty name clears the name. Permanent deletion requires typing the exact confirmation `DELETE <ID>`; cancellation or any other input leaves the record intact. Existing session APIs perform the database changes, including mastery reconciliation on deletion. The menu refreshes after each operation.

## IIIa.2 report and notice presentation

Menu coverage, group allocation and collective results, membership and other record reports use the shared selector. Single-Back notices (including errors and saved confirmations) wrap their full message and support Up/Down, j/k and Page Up/Down scrolling; Enter or Esc returns as before. The standalone timed-expiration result uses the saved menu palette and wrapped scrollable text, with duration input and validation kept separate from the scrolling results. Its E/U/R/Q/Esc actions are unchanged. Active examination screens and CLI report formats are intentionally unchanged.

If repertoire coverage has no currently eligible official questions, it displays an explanatory notice naming the database and directing the learner to check installed pools and effective dates. The application does not silently substitute synthetic, expired or future pools.
