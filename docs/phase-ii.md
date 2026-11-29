# Phase II roadmap

Status: proposed, deferred. This document records design intent, not authorization to implement. Phase I remains the priority. Individual features may be scheduled later, including Phase III.

## II-01: Generalized examination support

Expand beyond amateur radio to other examination and practice pools (e.g., CISSP). YAML configuration should identify question sources and appropriate import adapters. Source-specific parsing may be necessary; avoid assuming a universal format. Distinguish official examination pools from third-party practice questions and respect source licensing and access restrictions.

## II-02: Question pool editor

Provide a utility to create, read, update and delete questions and assemble custom pools when no suitable import source exists. Consider stable question identifiers, validation, answer choices, correct answers and optional explanations or figures. Define how edits affect existing learning history before implementation.

## II-03: Mastery retention and decay

Mastery is not permanent. Preserve the distinction between mastery acquisition and retention. Record sufficient per-learner, per-question timestamps and history to determine when reinforcement is due; verify the existing schema before adding fields.

Make decay or review intervals configurable. A mastered question should become eligible for review as retention declines (potentially using a configurable half-life). The precise decay model and consequences of a failed review remain open design decisions. Preserve historical mastery rather than silently erasing it.

## II-04: Focused mode and demonstration

Allow learners to focus on one or more complete pools (e.g., Technician before General) or a fixed subset, including randomly selected subsets (e.g., ten questions). Retain subset membership across sessions so progress is meaningful. Exclude mastered questions until reinforcement is due. When all selected questions are mastered, show a completion message.

Provide a demonstration using five questions that illustrates reinforcement back-off, the disappearance of mastered questions, completion, and simulated elapsed time (day, week, month, etc.) causing questions to become eligible again. Simulation should not corrupt real learning history or depend on changing the system clock.

## II-05: Interactive pool selector and study profiles

Provide interactive startup selection of pools and study options without requiring CLI arguments. Support focused mode and named, persistent configurations so learners can resume familiar study arrangements. Retain CLI access for automation and users who prefer it.

## II-06: Visual mastery indicator and configurable levels

Show a compact visual indicator in the quiz interface, preferably a circular segmented device progressing from empty through red and yellow to green at full mastery. Whether to display it before answering, after answering, or both remains open. Include a readable numeric or textual equivalent for terminal and accessibility constraints.

Derive the number of segments from the pool's configured reinforcement/back-off sequence (e.g., 1, 2, 4, 8). Do not hard-code four levels. Initially all questions in a pool share the same sequence; per-question customization is a possible later extension. Simple topics may need three levels, complex topics five or six; sixteen is a suggested practical upper bound, not a finalized validation rule.

Preserve the agreed learning semantics: a correct, confident first attempt earns immediate mastery. An initial failed examination establishes the starting point of the reinforcement cycle, not the first earned mastery level. Subsequent reinforcement advances mastery according to the applicable rules. Confirm exact transition rules against Phase I before implementation.

## Future consideration: multiple learners

Keep multiple learner profiles in scope for Phase II or III, particularly for teachers. Separate shared question content from learner-specific progress, mastery and study history. Do not implement multi-user infrastructure as part of Phase I solely for this possibility.

## Scope control

This roadmap is a backlog, not a release commitment. Resolve dependencies, acceptance criteria, migration requirements and scheduling before implementing individual items. No Phase I behavior changes are implied by this document.

## Phase IIb: visual mastery feedback

The visual indicator must convey the full meaning of textual mastery feedback, including progression, cycle budget, transitions, revocation, deferral, spacing and answer history. Preserve text presentation as a CLI option. Individual active-question feedback remains opt-in to avoid influencing confidence assessment.

## Phase IIa: examination pause

Space pauses the examination and response timer immediately. Conceal both panes and display the project name (proposed Test Foundry) and `Press Esc to resume` together at a new in-bounds location every five seconds. Ignore other keys while paused; Esc restores entry, scroll positions and examination state. Exclude paused duration from response latency. Consider latency in mastery scoring only in Phase IIb or III, after studying question complexity and timing validity.

## Phase IIb: historical difficulty selection

Use retained answer history to favor historically difficult questions both in initial population selection and mastered spacing filler selection. Keep difficulty separate from mastery and time-based decay. Weighting, recency and randomness remain open design decisions.

## Phase IIa: CLI output and question history

Default applicable reporting and administrative commands to human-readable output; offer `--json` with existing structured output preserved, valid JSON on stdout and diagnostics on stderr. Display lifetime question history as correct/total and rounded correctness percentage, independently of mastery.

## Phase III: Accessible colors

Allow configurable semantic colors for evaluation borders, answer letters and mastery indicators, accepting named colors and quoted hexadecimal RGB values (`#BB00CC`). Respect terminal capabilities, approximate unsupported colors, support monochrome, and retain non-color correctness cues.

## Phase IIa: Interaction refinements

Help (`h`) temporarily replaces the evaluation pane, respecting active-pane orientation; Esc restores its contents and scroll position. Space retains the previously specified full-screen pause behavior. Provide a temporary toggle for active-question mastery visibility without changing persistent configuration; key assignment remains open. Momentary press/release activation is deferred to capable terminal protocols, with configurable toggle fallback; Ctrl-M is not reserved.

Figure management must close application-owned figure windows on examination exit, including exit from the completion screen. Provide manual dismissal (proposed Ctrl-F). Retain windows during examinations by default; configurable automatic dismissal when the associated question leaves the evaluation pane is desirable but secondary to reliable exit cleanup. Application-controlled viewer ownership may be necessary.

## Future instructional material interaction

When instructional content becomes available, allow access both before answering the active question (Ctrl-R proposed) and after answering the most recently evaluated question (Ctrl-T proposed). Preserve ordinary CREG confidence entry. Record pre-answer and post-answer instructional access independently against the relevant presentation. Pre-answer access irrevocably makes that presentation nonqualifying for mastery, with the same mastery consequences as G regardless of reported confidence. Post-answer access must not alter the recorded answer, confidence or mastery transition. Esc restores the previous display. Proposed presentation is an overlay in the evaluation pane; exact key assignments, content provenance, storage schema and scheduling remain to be resolved before implementation.
