# User configuration

Copy `config.example.yaml` to `~/.config/ham-lme/config.yaml` (or under `$XDG_CONFIG_HOME`). Uncomment the mastery heading and any settings you wish to override. Missing or entirely commented files use defaults. The application never overwrites this file.

New adaptive exams reserve 30% of initial slots by default (rounded to nearest integer, halves up). Required IDs and class quotas take precedence; required outstanding questions count toward the reservation. Deferred questions are selected before reinforcing questions, oldest last attempt first, with randomized ties. Unused slots are filled normally. The reservation is not a ceiling. The selected population is shuffled together unless a plan explicitly disables randomization. Due repeat presentations still take priority.

The user policy applies when a plan does not specify a mastery policy. Explicit CLI cycle options override either policy. Review inherits its source policy; resume retains its saved policy. Conventional exams are unaffected.


## Reinforcement schedules

The `mastery.backoff` list specifies the minimum number of intervening answered presentations between successive qualifying reinforcement answers. Its length determines the number of stages; every value must be a positive integer. The default remains four stages, `[1, 2, 4, 8]`.

| Strategy | Backoff | Earliest mastery presentation |
| --- | --- | ---: |
| Standard (4) | `[1, 2, 4, 8]` | 20 |
| Wider spacing (4) | `[2, 4, 8, 16]` | 35 |
| Extended (5) | `[1, 2, 4, 8, 16]` | 37 |
| Gradual (6) | `[1, 2, 3, 5, 8, 13]` | 39 |
| Intensive (6) | `[1, 2, 4, 8, 16, 32]` | 70 |
| Uniform (4) | `[4, 4, 4, 4]` | 21 |

The last column assumes an initial nonqualifying answer at presentation 1 and each subsequent reinforcement answer qualifying at its earliest eligible position. Multiple targets can share intervening presentations. Actual examination lengths depend on answers, available spacing questions and cycle limits.

These are illustrative learning strategies, not empirically validated optimal schedules. Spaced retrieval does not require exponentially expanding intervals. The gradual six-stage example offers an additional qualifying retrieval compared with the extended five-stage example at nearly the same minimum presentation cost. The intensive example may be impractical for ordinary study. Prefer the standard schedule initially and evaluate alternatives using learner evidence. The separate time-based retention policy schedules reviews after mastery; backoff values are not units of elapsed time.

To try the gradual example, edit your personal configuration (not the repository template):

```yaml
mastery:
  backoff: [1, 2, 3, 5, 8, 13]
```

Existing examinations retain their saved policy when resumed; reviews and timed restarts inherit the source policy. Changing the personal configuration does not revoke previously earned repertoire mastery or retroactively recalculate completed attempts. Outstanding reinforcement carries its earned level into new examinations when that level is valid under the new policy; if it is outside the new stage count, reinforcement starts at level zero. A previously unseen question answered correctly with C or R still earns immediate mastery, regardless of the configured stage count.

## Active mastery display

Set the top-level boolean (not under mastery):

```yaml
# Show active question mastery in left pane before answering (default layout).
show_active_mastery: true
```

The default is false. This initializes the Show active mastery checkbox for new and fixed-subset examinations and supplies the display default for examinations without an explicit preference, including reviews and group examinations. A saved examination's explicit checkbox selection takes precedence when resumed. On the command line, --show-active-mastery or --no-show-active-mastery overrides the default or saved preference for the invocation. Press m during an adaptive examination to toggle the active display for that sitting; it does not change the configuration file. If the active question is on the right, its mastery follows it.


## Menu appearance

From the main menu, choose **Settings** to select Terminal default, Classic blue and yellow, Contemporary, Midnight or Monochrome, relaxed or compact menu spacing, and centered or cascading menu layout. Settings participates in the main-menu cascade; palette, spacing and layout pickers have submenu previews and retain the parent ancestry. Settings and Preview use the unsaved draft appearance; Save persists it immediately and Cancel or Esc discards it. Cascading reserves space for possible submenu previews, so vertical navigation does not recenter the active panel when a preview appears, disappears or changes size. Descending displays the ancestor chain and a possible child preview, shifting the panels horizontally to fit the new depth. Continuous box-drawing lines and junctions join the highlighted parent row to the child panel. Framed menus and quit dialogs use Unicode single-line borders, with ASCII fallback when the terminal encoding cannot represent them. Only the active panel accepts keys. Use h/Left to return to the parent, l/Right to open a highlighted submenu, and j/Down or k/Up to move the highlight. Enter activates a leaf action; horizontal movement never activates a leaf or quits at the root. These hierarchy keys also work in centered layout and narrow-screen fallback. When space is constrained, the oldest ancestor panels disappear first; if the active panel and a reserved preview cannot fit, previews are suppressed consistently at that width. A centered single menu is the final fallback; smaller terminals still fall back to compact or unframed navigation. Named color palettes color only the framed menu panels; the surrounding canvas is black with neutral white keyboard guidance. Terminal default and Monochrome retain terminal attributes. Classic uses extended palette indices 18 (dark blue, nominal #000087) and 227 (yellow, nominal #ffff5f) on 256-color terminals, instead of the theme-dependent basic ANSI blue and yellow. On basic terminals it uses the standard blue and yellow slots. Color palettes depend on terminal capabilities and color definitions; unsupported colors fall back to the terminal's normal attributes. These preferences affect framed navigation menus and data selectors. Record lists keep dense inline details, search and folding; short fixed-choice selectors respect relaxed spacing when space permits. Data selectors remain single panels, not cascading previews. On very small terminals they use an unframed compact view. The active examination display remains unchanged.

Appearance preferences are stored in a separate, application-managed YAML file beside the learner configuration: `~/.config/ham-lme/appearance.yaml` (or `$XDG_CONFIG_HOME/ham-lme/appearance.yaml`). This avoids rewriting `config.yaml` or its comments. You can also edit the appearance file by hand while the application is closed:

```yaml
palette: classic
spacing: relaxed
layout: cascading
```

Valid palette keys are `terminal` (default), `classic`, `contemporary`, `midnight`, and `monochrome`. Spacing is `relaxed` (default) or `compact`. Layout is `centered` (default) or `cascading`; existing appearance files without a layout retain centered behavior. Missing files use defaults. Invalid or unreadable files fall back to default rendering, but Settings reports the error and will not silently overwrite the file. Correct the file or move it aside to restore defaults. Save atomically replaces only the managed appearance file; comments added to that file are not retained. Back it up along with the existing learner configuration.

## Recommended Learning interval

Settings → Recommended Learning lets you select 4, 6, 8 or 10 presentations. Eight is the default. An asterisk marks the saved selection. Enter saves the highlighted interval immediately. Esc returns without changing it.

When unseen questions are available, Recommended Learning opens with one. At eight, the latest subsequent introductions are positions 9, 17 and 25 if the review backlog continues. Additional new questions can appear earlier. A lower number introduces more new material.

The setting applies to new Recommended segments. A resumed segment keeps its saved interval. Other examination modes do not use this setting. The private file `recommended-interval` lives next to `config.yaml` and stores a single decimal choice. Removing it restores the default. A malformed preference must be corrected or moved aside before editing in Settings.
