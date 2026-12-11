# Non-radio Learning demonstration

This original four-question mathematics example exercises the generalized Learning architecture, not an official qualification or a Practice Exam. Use a disposable database so nothing touches your regular learner history. The sample is bundled in the application and the same bytes are used by regression tests.

## Prepare an isolated environment

In a shell (Bash), from an installed current development build or the activated development environment:

```sh
demo_dir=$(mktemp -d)
demo_db="$demo_dir/learner.db"
tf() { ham-lme --db "$demo_db" "$@"; }
tf admin source example > "$demo_dir/math.csv"
tf init
printf 'Demo database: %s\nCSV document: %s\n' "$demo_db" "$demo_dir/math.csv"
```

The example command writes CSV only and does not require or initialize a database. `init` initializes the explicitly named database and may initialize normal user configuration if absent. To isolate configuration and automatic exports too, run the walkthrough in a subshell with XDG_CONFIG_HOME and XDG_DATA_HOME set to directories inside demo_dir before invoking init.

## Administer the program and source

```sh
tf admin program create demo-math "Demo Mathematics"
tf admin qualification add demo-math arithmetic "Arithmetic"
tf admin qualification add demo-math properties "Number properties"
tf admin source stage-local "$demo_dir/math.csv" --namespace demo:math --revision 1 --divisible --effective-from 2020-01-01
tf admin source review csv
tf admin source commit csv
tf admin source list
```

Before commit, the candidate is staged and is not an installed source. The report shows four active questions and a source checksum. After commit locate the numeric ID of namespace `demo:math` (do not assume a particular ID). Set `source_id` to that ID and assign two overlapping subsets:

```sh
# Replace 7 with the ID shown by source list.
source_id=7
tf admin source assign "$source_id" demo-math arithmetic --question math-add --question math-even --question math-zero
tf admin source assign "$source_id" demo-math properties --question math-zero --question math-prime
tf admin source inspect "$source_id"
tf program select demo-math
```

Equivalent terminal workflow: `tf menu`, Administration > Programs > Create program (single qualification); Qualifications > Add qualification twice; Sources > Acquire and review sources > Stage local CSV document. Read the format help, browse to the generated file, enter the namespace/revision and select Practice, Divisible, effective start 2020-01-01 and no expiry. Review then install the staged candidate with explicit Continue and confirmation. Sources > Assign source to qualification, select the two respective subsets above. Inspect source to verify provenance and the two assignments. Settings > Active program > Demo Mathematics.

## Learn and verify shared evidence

The source contains:

| Identity | Question type | Correct answer | Membership |
|---|---|---|---|
| math-add | Three-choice single | 12 | Arithmetic |
| math-even | Four-choice multiple | 2 and 4 | Arithmetic |
| math-zero | True/false | True | Both |
| math-prime | Five-choice multiple | 2 and 5 | Number properties |

The labels and answer order shown in an examination may differ from the CSV order. Use the displayed number(s), a hyphen and CREG (e.g. `2-C` or `1,3-C`); choose your actual confidence during normal study. For this controlled acceptance walkthrough use C for correct answers.

```sh
tf exam --qualifications arithmetic --questions 3 --adaptive --seed 7 --instant --name "Arithmetic demo"
```

Complete all three correctly. In the menu, Repertoire coverage should report Arithmetic 3/3 practiced, Number properties 1/2 practiced, total 3/4. The shared question contributes to both qualifications but is counted once in the total. The total cannot launch combined Learning while single-qualification policy is in effect. The correct C response to the shared question has one mastery/retention identity, not two independent records.

Enable combined scope through Administration > Programs > Qualification selection policy, or:

```sh
tf admin program policy demo-math multi
tf exam --qualifications arithmetic,properties --questions 4 --seed 7 --instant --name "Combined demo"
tf list --program demo-math
```

Complete all four. The combined examination has four distinct questions, not five. Coverage is now 4/4. The per-qualification counts remain 3 and 2. Export using the combined examination ID from list:

```sh
tf export "Combined demo" --output "$demo_dir/combined.json"
tf program select amateur-radio
tf list --program demo-math
tf list
```

The diagnostic export is version 2, with typed displayed positions, original identities and the retained scope. Switching programs does not remove historical examinations or change their scope. You can review or resume a retained examination across program changes.

## Acceptance checks

- Help, native chooser (where installed), terminal browsing and cancel work without installing anything.
- Source overview, provenance and qualification assignments are readable.
- Single and combined qualification selections enforce the configured policy.
- Numbered responses, CREG, evaluation and review work for both question formats.
- Combined counts and shared mastery/retention identity match the expectations above.
- Radio program remains selectable; radio question pools are not acquired by this walkthrough.

Automated tests execute actual CLI administration and Learning persistence in a disposable database, using deterministic displayed-snapshot responses instead of human key entry. Native GUI interaction and the visual acceptance checks remain manual. Delete only the disposable directory when finished; do not delete the regular ham-lme database.
