# Learner navigation and the Learn-o-Meter

Owner decisions for implementation. The Learning meter uses the existing session scope pending Focus navigation.

## Current delivery

The main menu offers F to select a qualification-level Focus and L to continue the latest Focus session for the active program. P opens the Practice menu. A fresh start uses the existing adaptive session and immutable scope. New checks retained attempts at creation, independent of allocation. Older records remain accessible through examination history. Full single-segment retirement, subject filters, in-session changes and mastery celebrations remain planned.

## Learn and Focus

Show L Learn, F Focus and P Practice alongside history and settings. Display the current selection. Focus combines one or more qualifications and optional subject groups with a study choice (Recommended, New, Weak, Due or All). Allow changes during Learning. Cancelling preserves the segment.

Keep at most one active or suspended learning segment per learner. Space pauses. Saving on quit offers Continue or change Focus on return. Resume against current evidence. Committing a different Focus ends the previous segment. Returning to General/Weak after Technician/New starts a fresh segment. Keep all learner evidence and outstanding mastery obligations. Preserve historical examination records through the transition.

Recommended uses existing adaptive spacing and priorities for recovery, overdue review, weak questions, unseen material and reinforcement of the weakest mastered questions. Avoid starving unseen material. New introduces questions unseen by this learner and retains misses for reinforcement until mastery. When none remain to introduce, explain why New is unavailable for a fresh segment. Allow pending reinforcement to finish.

Celebrate complete mastery and offer continued work on the weakest questions or a change of Focus. Determine mastery with the existing algorithm. A blue question can already be mastered.

## Recommended Learning

Approved behavior: choose one presentation at a time. Open each new Recommended segment with an unseen question when available. Continue introducing unseen material even against a sustained review backlog. Preserve reinforcement spacing. Explicit Weak, Due and Practice selections retain their own semantics.

The selector in `recommended.py` takes a ranked list of lifetime-unseen IDs, eligible mastery states, ranked reviews and optional mastered filler. Supply a fresh view of these inputs each time. Exclude questions with retained attempts from the unseen ranking even if they have no mastery projection. Preserve shared identity within the chosen subject scope.

Approved initial default: eight presentations, adjustable in Settings. with interval N, offer another unseen question no later than N positions after the last introduction. For N = 8, a continuously backlogged learner gets new material at 1, 9, 17 and so on. The reserved position can delay a due reinforcement. It never shortens the minimum gap. Other positions prefer the oldest eligible reinforcement, then ranked reviews, then additional new material before filler. If every remaining candidate is blocked, return no question. Refresh the counter only after an answer is saved, even when incorrect. Resume retains position and the last introduction. Repainting or pausing earns no credit.

Run `python scripts/simulate_recommended.py` from an editable installation for a synthetic comparison. Each interval gets the same 100 seeds, five initial recoveries, an ample review backlog and 100 answers. Illustrative qualification rates are 55% for new material, 90% for reviews and 95% for drills. Open counts include deferred work. This measures allocation under assumptions, not retention gains.

Use start_coverage() for a new Recommended segment. Retain its interval on resume. The scoped menu freezes the whole eligible repertoire, interval and retention policy at creation. The adaptive scheduler commits one pending presentation at a time. First retained attempts determine the last introduction, so rollback restores the cadence. Unvisited mastered questions with overdue reviews take priority over optional introductions. After fresh material runs out, remaining candidates and spacing fillers use the existing adaptive completion rules. This entry precedes the broader Focus interface.

## Learn-o-Meter

Use the rightmost column, with digits 0 through 9 at ten-percent intervals from the bottom. The upper edge represents 100%. Count distinct questions in the selected qualifications and groups before filtering by study choice. A proposed main menu meter uses the learner's whole eligible population. Omit the meter during Practice.

| Bottom to top | Evidence |
| --- | --- |
| Red | Recovering, or outside the introductory window without both mastery and adjusted accuracy above 75% |
| Green | Mastered with adjusted accuracy strictly above 75%, outside blue |
| Blue | Never missed, from encounter 1 through M + 1 inclusive, where M is the mastery requirement |
| Dark | Never encountered |

A miss permanently rules out blue. Count the first miss in each recovery period, including on first exposure. Ignore intermediate attempts, even further misses, and credit the correct answer restoring mastery. Initial error-free learning earns its first credit at mastery. After mastery, correct answers count even before the next review. Calculate this display-only percentage from retained attempts in insertion order. Never feed it into scheduling, selection or grading.

For 20 questions with 5 red, 5 green, 1 blue and 9 unseen, boundaries are 25%, 50% and 55%. Returning to a scope with unchanged evidence and policy reproduces its counts. A shared question can change both scopes and counts once in their union.

The stored meter reads submitted attempts across Learning and Practice, including typed answers. A displayed but unanswered question contributes no encounter. An incorrect answer counts as a miss. A correct guess counts as an encounter and the existing mastery projection decides its credit. A correct Practice answer alone cannot restore mastery. Explicit evidence deletion follows existing history reconciliation. Switching Focus never deletes evidence. Callers supply eligible subject IDs and the introductory threshold M.

## Practice

Allow Practice independently of suspended Learning. Administrators define groups, composition and passing rules. Learners select a predefined exam. Support groups independently of radio identifiers. For Technician simulation draw one eligible question per specified group, independent of mastery. Preserve existing fixed and generated definitions.

Use Learning spacing and lettered single-choice answers. Remember immediate submission or editable selection confirmed by Enter. Support optional timing and Space pause, with untimed practice by default. Retain history and defer feedback until completion.

## Proposed delivery and acceptance sequence

1. Verify count boundaries, recovery, empty populations and overlapping scopes with deterministic tests.
2. Map persisted learner evidence to counts. Check historical data, confidence and shared identity against real database fixtures. Render and test resizing, palettes, rounding and small scopes.
3. Add Focus and segment navigation. Test pause, save, resume, cancellation, replacement, mastery celebration and preservation of legacy records.
4. Test independent Practice launch, common layout, both submission preferences and shuffled choice identity.
5. Validate administrator-defined group allocations, including missing groups and overlapping membership, before offering provider-specific simulations.
