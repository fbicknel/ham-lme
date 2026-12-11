# Program-aware Learning navigation

Settings > Active program selects an existing program in the learner database; confirmation persists immediately and returns to the main menu, while Appearance keeps its own Save/Cancel draft behavior. The main menu indicates the active program. New examination > Configure examination selects available qualifications, using a single selector unless the program explicitly permits a combined scope. Repertoire coverage uses the current program's eligible question union, with shared question identities counted once in the total. For a single-qualification program with multiple populated qualifications, total coverage is shown but not selectable as a combined examination. No new examination category is introduced.

Ordinary CLI Learning creation follows the active program:
```sh
ham-lme program list
ham-lme program select security
ham-lme exam --qualifications alpha --questions 10 --adaptive --instant
ham-lme exam --program amateur-radio --classes T --questions 10
ham-lme list --program security --json
```
Program codes and generalized qualification codes are exact and case-sensitive. Legacy --classes retains uppercase normalization and is radio-only. A program override does not change the preference. When there is one qualification or combined selection is enabled, omitting qualification arguments selects the configured qualification(s); otherwise an explicit selection is required. No CLI population is inferred from another program.

Resume, review, manage and unfiltered history remain global and use original retained snapshots, not the active preference. Radio fixed-subset v1, radio plans and coverage-group creation are still radio-specific; unsupported scope is rejected instead of silently switching. Radio subset v1 export rejects source-owned or reassigned questions it cannot faithfully identify. Legacy analyze coverage remains a radio report pending CLI report integration. Source and qualification administration and Practice Exams remain future slices.
