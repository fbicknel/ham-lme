# User configuration

Copy `config.example.yaml` to `~/.config/ham-lme/config.yaml` (or under `$XDG_CONFIG_HOME`). Uncomment the mastery heading and any settings you wish to override. Missing or entirely commented files use defaults. The application never overwrites this file.

New adaptive exams reserve 30% of initial slots by default (rounded to nearest integer, halves up). Required IDs and class quotas take precedence; required outstanding questions count toward the reservation. Deferred questions are selected before reinforcing questions, oldest last attempt first, with randomized ties. Unused slots are filled normally. The reservation is not a ceiling. The selected population is shuffled together unless a plan explicitly disables randomization. Due repeat presentations still take priority.

The user policy applies when a plan does not specify a mastery policy. Explicit CLI cycle options override either policy. Review inherits its source policy; resume retains its saved policy. Conventional exams are unaffected.
