# Functional specification

## Scope
Local offline examination preparation for Technician, General and Amateur Extra. Keep the exam engine independent of the terminal UI. Use SQLite, explicit schema migrations, YAML plans and diagnostic exports.

## Interface
Two panes separated by a vertical divider. Left: previous question, all choices, correct and selected answers, confidence, official ID and class, running score, progress and class statistics. Right: current question and LME input (CC or C-C, case insensitive). On submission persist the response before advancing. First question: left shows initial parameters. At completion right shows summary and actual export path; left retains last evaluation. Support resize, wrapping, scrolling, pause/resume, invalid input handling and review. Simulation mode defers feedback. Official figures must be accessible; viewer implementation remains open.

## Selection
Support survey, adaptive, focused and official simulation modes. Configurable quantity and classes. Sample without replacement within an exam; independently shuffle question order and safe answer choices. Preserve original answer IDs and meaning of order-dependent options. Persist selected questions and answer permutations for resumption. Use deterministic seeds in tests.

## Data
Version official pools by class, effective dates, revision and source. Preserve verbatim questions, choices, keys, figures, withdrawals and historical revisions. Validate counts and unique IDs against source. Tag topics and supporting knowledge. Keep synthetic fixtures separate from official data. Store every attempt, timestamp, confidence, question revision, displayed and original answer identifiers, correctness and elapsed time.

## Exchange
Versioned YAML plans specify quantity, classes, topic weights, optional question IDs and weak/unseen/retention allocations. Validate plans and report shortages explicitly. Export diagnostic history with sufficient question identity and revision information for review. Keep personal databases and exports local.

## Milestones
1. Scaffold and tests.
2. Schema and synthetic dataset (30 questions, ten per class; additional revision/withdrawal fixtures).
3. Selection, scoring and session engine.
4. Two-pane curses UI.
5. YAML plans and exports.
6. Acquire, audit and classify official pools before production study.
7. Adaptive selection, retention and official simulations.

## Acceptance
pytest covers database, imports, selection, scoring, session persistence, YAML and UI state transitions. Manual terminal acceptance testing covers rendering and figures.
