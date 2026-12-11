# Local Administration

The main menu includes **Administration**, with separate Programs, Qualifications and Sources sections. This is a workflow boundary only: the current single local user has administrator access. It is not authentication, access control or RBAC. Learner Settings still selects the active program, and learner Manage still organizes personal examination history. Program creation does not implicitly activate the program or assign sources.

Programs: create a stable code and display label, choose single/combined qualification capability (single is the default), rename the label, or change selection policy. Qualifications: append a stable code within a selected program, or edit its display label. Existing identities and historical examination scopes remain unchanged. Deleting or changing stable identities is not implemented.

Sources: inspect the registered source identity, provenance, effective publication history and qualification assignments. Select an entire source, or choose identities from the currently eligible active/deprecated publication when the source is divisible. All administrative assignments created here are local, not provider endorsements. Each pending new-question decision is made separately for its assignment. Terminal mutations require confirmation; cancellation does not write. Synthetic sources remain separate, and reserved NCVEC registry entries may be visible before acquisition.

Equivalent CLI (JSON output; codes case-sensitive):
```sh
ham-lme admin program create security "Security"
ham-lme admin qualification add security alpha "Alpha"
ham-lme admin program policy security multi
ham-lme admin program list
ham-lme admin source list
ham-lme admin source inspect 7
ham-lme admin source assign 7 security alpha --whole
ham-lme admin source assign 8 security alpha --question q1 --question q2
ham-lme admin source pending
ham-lme admin source decide 3 q3 include
```
CLI subset assignment accepts explicitly supplied known stable source identities, including retained historical identities; only eligible current revisions enter Learning. The terminal subset picker is limited to the currently eligible publication. Divisibility, membership authority, assignment conflicts and per-assignment lifecycle rules are enforced by the shared installer/assignment API. Assignment changes/removal, public exchange formats, Practice Exams and RBAC remain subsequent work. See [source acquisition](source-acquisition.md) for staged imports. Existing radio pool commands remain compatible.

Source inspection opens a read-only overview with separately labeled identity and current publication fields. Enter opens the details selector: publication history, individual publication provenance (complete URL and checksum), and explicit qualification assignments. Up/Down or Page Up/Down scrolls long reports; Escape returns or cancels. Built-in radio membership is distinguished from explicit assignments.

To add a qualification, choose **Administration > Qualifications > Add qualification**, then select the parent program (including a program with no qualifications yet). Enter the stable qualification code and display name in the next two screens, confirm, and acknowledge the success notice. Assign a source separately. The parent selection alone does not create a qualification.

Administration > Practice Exams provides create and inspect workflows for immutable local examination definitions. See [Practice Exams](practice-exams.md) for options and limitations.
