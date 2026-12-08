# User configuration

Copy `config.example.yaml` to `~/.config/ham-lme/config.yaml` (or under `$XDG_CONFIG_HOME`). Uncomment the mastery heading and any settings you wish to override. Missing or entirely commented files use defaults. The application never overwrites this file.

New adaptive exams reserve 30% of initial slots by default (rounded to nearest integer, halves up). Required IDs and class quotas take precedence; required outstanding questions count toward the reservation. Deferred questions are selected before reinforcing questions, oldest last attempt first, with randomized ties. Unused slots are filled normally. The reservation is not a ceiling. The selected population is shuffled together unless a plan explicitly disables randomization. Due repeat presentations still take priority.

The user policy applies when a plan does not specify a mastery policy. Explicit CLI cycle options override either policy. Review inherits its source policy; resume retains its saved policy. Conventional exams are unaffected.


## Active mastery display

Set the top-level boolean (not under mastery):

```yaml
# Show active question mastery in left pane before answering (default layout).
show_active_mastery: true
```

The default is false. This initializes the Show active mastery checkbox for new and fixed-subset examinations and supplies the display default for examinations without an explicit preference, including reviews and group examinations. A saved examination's explicit checkbox selection takes precedence when resumed. On the command line, --show-active-mastery or --no-show-active-mastery overrides the default or saved preference for the invocation. Press m during an adaptive examination to toggle the active display for that sitting; it does not change the configuration file. If the active question is on the right, its mastery follows it.
