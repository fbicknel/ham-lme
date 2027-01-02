# User guide

## Learn, Focus and Practice

Use uppercase shortcuts at the main menu. Lowercase l still opens a submenu.

- **F** opens Focus. Choose qualifications, using Space to change checkmarks when combining them. Open **Choose focus >** or press Enter on a qualification. Press Enter on a study choice to start. Esc or Left backs up without committing a change.
- **L** continues the latest unfinished Focus session for the active program. If there is none, or the latest one ended or was archived, it opens Focus. Use `:wq` to save your place. The Learn row shows the most recent selection.
- **P** opens Practice Exams. Choosing an exam and confirming its launch remain separate steps.

**Recommended** combines introductions, reinforcement and review. **New** targets questions you have never answered. An unanswered question in another exam still qualifies. **Weak** targets questions needing recovery, **Due** targets scheduled reviews and **All** covers the full selection. Shared questions count once. Empty choices are disabled. Existing adaptive spacing can bring in supplementary questions from the selected qualifications to finish a recovery.

Starting another Focus session changes what L continues. Prior examinations and their evidence remain available in history. **Resume examination** still handles sessions started through Configure examination.

## Recommended Learning

Choose **New examination → Configure examination**, select your qualification(s), then choose **Select examination type >** and press **Enter** on **Recommended Learning**. The first question opens immediately. The full eligible selection is available for study without setting a question count. Shared questions count once.

With unseen questions available, the first one is new. The default interval of eight means at most seven other answers between introductions. Ready drills and overdue reviews can fill those spaces. If neither is ready you may see new material sooner. Use Help / About to compare the Unseen count in the same scope before and after answering.

Use `:wq` to save and quit. Resume keeps the pending question, answer order and original interval. Changes in **Settings → Recommended Learning** apply to future starts. This mode uses the existing adaptive completion and cycle limits. Practice and explicit Weak or Due selections are unchanged.

## Getting started

Follow the [installation instructions](../README.md). Initialize the database, install the official pools, and verify their integrity:

```sh
ham-lme init
ham-lme pool pull --classes T,G,E --commit
ham-lme pool status
ham-lme pool validate
```

T, G and E denote Technician, General and Amateur Extra. The pool downloader needs internet access; installed questions and figures are available offline. Pool pull without --commit stages changes for review rather than installing them. Use pool review, pool commit or pool discard to manage a staged candidate.

## Interactive examination selector

Run `ham-lme` or `ham-lme menu`. New creates an examination, Resume continues an unfinished one, Review creates a new examination from a completed one, and Manage renames, archives, restores or deletes retained examinations.

In **New examination > Configure examination**, use Space to toggle qualifications. Move down to **Select examination type >** and press Right, l or Enter. Enter on a qualification also continues with the current checkmarks. Select at least one qualification to proceed. Back or Left from the type menu returns to your checked qualifications.

Use j/k or Down/Up to move, Right/l to open a row marked >, and Left/h or Esc to go back. Enter opens a menu or activates an action. Starting Recommended Learning, saving a preference and confirming changes require Enter. Left at the main menu stays there. In grouped lists the horizontal keys still fold and expand. Search and text entry keep their editing keys.

 Main Menu > Settings changes menu colors, spacing and centered/cascading layout; Preview shows the draft, Save applies it, and Cancel discards it. See [menu appearance](configuration.md#menu-appearance).

Search is available in record lists (examinations, review histories, groups, subsets and detailed allocation reports). Press / to filter by key, label or detail; Enter finishes editing the filter and Esc restores the previous filter. Search can reveal folded records. Short fixed-choice menus, pool selection, coverage summaries and simple notices omit search; use arrows or j/k instead.

The examination configuration form displays its settings together. Tab/Shift-Tab or Up/Down moves focus; Enter advances. Space toggles checkboxes, Left/Right changes choices, Backspace edits text and Ctrl-U clears text. At the final action row, Left/Right selects Start, Save or Cancel and Enter activates it. Escape returns to the preceding step without creating an examination. Save retains the selected population and presentation options for interactive Resume without starting a sitting. Discarding that later sitting restores its entry checkpoint rather than deleting the saved examination.

### Quit from any menu depth

Ctrl-Q and :q (followed by Enter) request application exit with a centered confirmation dialog over the current screen that defaults to No. Cancelling restores the underlying menu, selection or unfinished text. :q! followed by Enter exits without asking. q/Esc retains its normal Back behavior. Colon commands work in menu navigation and non-text form controls; while editing a search, filename, name or other text field, colon is literal text and Ctrl-Q remains available. Confirmed quit discards unsaved menu drafts, never deletes or rolls back previously saved examinations or learner history. Active examination screens retain their existing session-exit controls.

Interactive curses sessions temporarily disable terminal XON/XOFF software flow control (IXON, IXOFF and IXANY where supported), disable VINTR, ignore SIGINT and reserve SIGUSR1/SIGUSR2 as no-ops. SIGHUP, SIGQUIT, SIGTERM, SIGTSTP and other terminal settings are unchanged. Original terminal attributes and signal dispositions are restored on normal return or Python exception unwinding; SIGKILL and other abrupt fatal termination cannot guarantee cleanup. Noninteractive commands are unaffected. If necessary, recover a terminal after abrupt termination using `stty sane`.

## Choose a study mode

| Command | Purpose |
|---|---|
| `ham-lme exam --questions 10 --instant` | Conventional fixed-length practice |
| `ham-lme exam --adaptive --questions 20 --instant` | Adaptive mastery practice |
| `ham-lme exam --adaptive --classes T --questions 20` | Technician-only practice |
| `ham-lme exam --adaptive --until-mastered --questions 10` | Remove the per-question cycle limit |
| `ham-lme exam --adaptive --max-mastery-cycles 3` | Override the cycle limit for this session |

Conventional practice is not a guaranteed simulation of the official FCC examination composition or passing criteria. Adaptive question counts describe the initial distinct population, not the eventual number of presentations. Both modes retain answer history and contribute to persistent mastery.

## Answering questions

Enter the displayed letter A–D followed by your confidence:

| Code | Meaning |
|---|---|
| C | Certain: you know or recall the answer |
| R | Reasoned: you derive the answer |
| E | Elimination: you narrow the choices |
| G | Guess: you lack a reliable basis |

For example, BC means answer B, certain. With --instant the complete entry submits automatically; otherwise press Enter. Answer honestly before viewing feedback. Correctness and confidence are separate: a correct E or G earns conventional score credit but does not qualify for mastery.

## Adaptive mastery

A previously unseen question answered correctly with C or R becomes mastered immediately. Other answers establish reinforcement. The default progression requires qualifying answers after at least 1, 2, 4 and 8 intervening presentations. The number of stages and intervals are configurable; see [reinforcement schedules](configuration.md#reinforcement-schedules) for alternative four-, five- and six-stage examples. A nonqualifying reinforcement response resets progression and consumes a cycle. The initial failure on an unseen question does not consume a cycle. The default limit is two cycles per question per examination. A mastered question can lose mastery after a nonqualifying answer.

Due reinforcement takes priority; other initial questions and mastered filler provide spacing. The scheduler never deliberately shortens the required interval. A session may finish with all questions mastered, cycle limits reached, or insufficient eligible spacing. Unlimited cycles do not remove the spacing constraint.

Conventional answers can establish initial mastery or revoke it, but cannot advance reinforcement levels. Retained reinforcement progress carries into later adaptive examinations, with a renewed cycle budget. The configured outstanding percentage reserves initial selection for outstanding questions when available; it does not force them to appear first.

### Supplementary questions in focused examinations

When a focused adaptive examination needs intervening questions for reinforcement spacing, it draws supplementary questions from the selected repertoire. An incorrect supplementary answer opens a centered dialog: Yes — Reinforce adds the question as a target in this examination; No — Defer (the default) leaves it weak for future study. Use Left/Right and Enter, press Y or N in either case to choose immediately, or press Esc to defer. The study timer is paused during the dialog.

A correct supplementary answer with E or G confidence still counts as correct for scoring but resets its mastery progression to zero. No dialog appears, and the question does not become a reinforcement target in the current examination. Initial and promoted targets continue under the normal reinforcement rules.

### Learn-o-Meter

During Learning, read the rightmost column from the bottom up. Digits 0 through 9 mark 10% steps, with 100% at the top. The meter counts each question once across the session's selected qualifications, including questions outside the current exercise. Older radio sessions without a saved scope use their recorded population. Unknown scopes have no meter.

| Band | Monochrome | Meaning |
| --- | --- | --- |
| Red | ! | Needs work |
| Green | + | Mastered with adjusted accuracy above 75% after the introductory period |
| Blue | ~ | First two answered encounters without a miss |
| Dark | blank | Unanswered |

The first qualifying answer can establish mastery. Blue includes one further encounter. A miss ends blue eligibility even after recovery. Evidence includes Practice answers, which alone cannot grant mastery. Bands round to whole rows. The bottom 0 stays red while even one question needs work, so a small red share can look larger than its percentage. Press h for exact counts and the legend.

Adjusted accuracy affects only the display. A miss counts once, including on first exposure. During recovery, all answers are practice until the answer restoring mastery earns one success. That gives 1 out of 2 (50%) after an initial miss and recovery. Each later correct answer counts immediately, even in the same sitting. Three more give 2/3, 3/4 and 4/5. A mastered question stays red at exactly 75% and turns green at 80% in this example. A fresh miss always turns it red. The underlying answer history, mastery and review schedule remain unchanged.

## Terminal controls

The active question is on the left by default. The evaluation pane shows the preceding answer, running score and adaptive mastery information. Its border is green for correct and red for incorrect when terminal colors are supported. Correct C/R answers are qualifying; the border alone does not indicate mastery. Mastery progress bars in both panes use blue for unseen questions, red for zero earned reinforcement stages, orange for early progress, yellow for middle progress, lime green for late progress, and green for mastery. With the default four stages, the intermediate colors correspond to one, two and three earned stages respectively. Custom stage counts use the same proportional thresholds (below 50%, 50% to below 75%, and 75% to below 100%). Basic-color terminals substitute yellow for orange and green for lime; monochrome terminals retain the exact numeric and textual status.

| Control | Action |
|---|---|
| Up / Down | Scroll active pane |
| PgUp / PgDn | Scroll evaluation pane |
| F2 / F3 | Open active / previous question figure |
| Esc | Clear entry or cancel command |
| Q | Y saves and leaves, D discards changes and leaves, Esc cancels |
| :w or :w! | Set a checkpoint for submitted answers |
| :wq, :wq!, :w!q or ZZ | Keep progress and leave the examination |
| :q or :quit | Leave immediately if unchanged, otherwise confirm discard |
| :q! or :quit! | **Discard changes and leave immediately** |
| ZQ | Confirm discard and leave |
| Ctrl-Q | Confirm saving and quitting the application |
| :export | Write diagnostic JSON without moving the checkpoint |

Colon commands require Enter. In a Learning examination, leaving returns to the menu when launched there. Enter, N and Esc cancel exit dialogs. Practice has separate controls.

**Changed behavior** — previously :q! retained work and :w exported JSON. Use :wq to keep work and :export for JSON. A discard deletes a new, never-saved sitting. After resume or :w it restores that boundary, including the scheduled question. For example, answer two questions, type :w and Enter, answer another, then type :quit! and Enter. The first two answers remain. A partial entry is not a submitted answer. The database still records answers as you go for crash recovery. Resuming establishes a fresh checkpoint. Completion still exports automatically. Use --active-right to reverse panes, or --show-active-mastery to show individual mastery before answering. Both options are available on exam, resume and review. Set the top-level configuration option show_active_mastery: true to enable the display by default, or use --no-show-active-mastery to override it for an invocation. Figures use an external viewer; see [figure viewer](figure-viewer.md). The minimum terminal size is 64 columns by 12 rows; a larger terminal is recommended.

### When a timed examination expires

Expiration retains the examination and all submitted answers. Choose E to extend the same examination with additional time, U to continue the same examination untimed, or R to restart the timed examination with a fresh time allowance. Restart creates a new examination using the original question population, with no answers submitted in the new attempt. Previously earned repertoire mastery and the original examination history are retained. Subsequent answers affect mastery normally. Q or Esc leaves the expired examination available for later resumption.

## Sessions and review

```sh
ham-lme list
ham-lme resume
ham-lme resume 12
ham-lme review
ham-lme review 12
ham-lme review 12 --outstanding
ham-lme export 12
ham-lme export 12 --output review.json
```

Resume continues an unfinished session with its saved question order. Review creates a new adaptive session from a completed examination, inheriting current mastery and leaving the source intact. Without an ID, review uses the latest completed session; resume uses the latest unfinished session. Outstanding review restricts the initial population to currently unmastered source questions. Mastered questions can still supply filler.

Diagnostic exports include answer ordering, selected answers, confidence, correctness, response times and adaptive mastery transitions. Completed examinations automatically export. These files contain your study history; share only when intended. Discard deletes the selected session and reconciles mastery using retained evidence.

## Configuration and maintenance

See [configuration](configuration.md) and [data locations](data-locations.md). Uncomment the parent mastery key and desired settings in the installed YAML template. Defaults are 30 percent outstanding, backoff [1,2,4,8], two cycles. Existing configuration is preserved by init. New adaptive examinations use current configuration; retained sessions use saved policy.

Close active examinations before backing up or upgrading. With sqlite3 installed, a default database backup can be made using:

```sh
sqlite3 ~/.local/share/ham-lme/ham-lme.db ".backup 'ham-lme-backup.db'"
```

Use your actual database path if overridden. Back up configuration separately. See the README for upgrades.

## Troubleshooting

- Command not found: check pipx list and pipx ensurepath; reopen the terminal. Development installations require the appropriate virtual environment.
- Database missing: run ham-lme init. For existing databases use --db PATH before the subcommand.
- Database upgrade required: back up, then run init against that same database.
- No questions available: verify pool status and install effective official pools for the selected classes. Synthetic demo questions are separate.
- Figure viewer unavailable: install a desktop image viewer and xdg-open; headless terminals may not support viewing.
- Terminal too small: enlarge it to at least 64 by 12.
- Export failed: retry with ham-lme export ID --output PATH.
- Unexpected answer ordering: some questions are protected from shuffling; see [shuffle audit](shuffle-audit.md).

Use ham-lme --help and ham-lme SUBCOMMAND --help for current command options.

### Examination management and session rollback

An examination is persistent; a session is one interactive sitting. Answers are committed individually. Discard restores the entry checkpoint when resuming, or removes a newly created examination on its first sitting. Unexpected termination retains committed answers. Use `ham-lme list` to list examinations and `ham-lme delete ID --yes` for permanent deletion. Do not run concurrent interactive writers against the same database.

## Reporting and question history

Pool commands default to readable text. Append `--json` to any pool
subcommand to retain its previous JSON format, for example
`ham-lme pool status --json`. Examination lists support `ham-lme list --json`.
Errors remain on stderr. Diagnostic export files retain their existing format.

Learning shows recent answers (| correct, . incorrect, __ older answers omitted), the adjusted percentage and a block matching the question’s Learn-o-Meter band. When an answer changes a previously seen question’s rating, the previous-question pane shows the old block, an arrow and the new block. First answers and unchanged ratings show only the current block. The arrow lasts until the next answer or exit. A dash means no scored result yet. The percentage uses the entire retained history for this revision, including archived sessions and excluding discarded answers. The color also reflects current mastery and introductory status. For example, a new miss can turn a 90% question red. Enable `--show-active-mastery` to see history for the active question too.


### Diagnostic export privacy

Learning completion automatically attempts a JSON export. The file can contain questions, correct answers, selections, confidence, timing, names and mastery history. Treat it as private. A later rollback or deletion does not retract an existing export.

The default database uses the application data directory's `exports` subdirectory. Other databases use `exports` under the working directory. The name is `<database-stem>-session-<id>.json`. Use a trusted working directory. Databases with the same stem and session ID can replace the same regular file. Explicit CLI destinations also replace existing regular files.

The exporter refuses symbolic links at the output filename, special files, the active database and its SQLite journal, WAL and shared-memory names. Use a trusted parent directory. Newly created export directories and files are private on Linux. Existing directory permissions are unchanged. If automatic export fails, the completed sitting remains in the database. Use `ham-lme export SESSION --output FILE` to retry.
