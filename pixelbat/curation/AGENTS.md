# Curations made by programs

How any program or agent that curates a sort must log its decisions, so that a person can review them in the app by
confidence and tag. The app enforces the format; this file is the convention every curator follows.

## A curation

A program's curation is an ordinary curation of the sort, `<sort>/curation/logs/<name>.jsonl`, made by posting each
decision to the app (`POST /`, as the page posts it). A curation is never rewritten: to revise one, make a new one
(empty, or a copy of another) and post to that.

## Every decision

Every merge, label and keep-apart a program posts carries:

| field | value |
|---|---|
| `user` | the curator, e.g. `claude` |
| `by` | the step that made it, e.g. `2 of 3 reviewers`, `investigator`, `scan` |
| `confidence` | `sure`, `likely` or `unsure` |
| `tags` | short names of what a person would check, `[]` when nothing |
| `why` | the reason in a sentence, with the numbers it rests on |

The app refuses a decision with a confidence outside the three levels or with any of these fields missing.

- `sure`: the evidence decides it; a careful person would decide the same without looking further.
- `likely`: the best reading of the evidence, which leaves real room for the other answer.
- `unsure`: the evidence does not decide it; the decision is the safe default (units kept apart, the permissive label).

A confidence is about one decision: a merge's is about the merge, a label's about that unit's label, a keep-apart's
about keeping those units apart. Units given one label with different confidences or tags are posted as separate
label decisions.

## Tags

Standard tags, used by every curator under exactly these names:

- `possible oversplit`: on a keep-apart decision whose units may be one neuron. Every set of units a curator leaves
  apart that may be one neuron is posted as a keep-apart decision with this tag: merges proposed by anyone and kept
  apart, and nearby pairs with an empty correlogram centre between them that nobody merged.

Other tags are the curator's own: a few lowercase words naming the rule or the weak evidence a decision rests on
(e.g. `presence`, `timing untestable`), reused verbatim so that the decisions sharing one are listed together, and
listed with the curator's rules (the spike-curation skill: `references/rules.md`).

## Review in the app

Reviewing a curation is curating it with every decision already made: what the person leaves stands, what they change
is their own decision. A curation with program decisions opens on "not sure": every unit not yet approved with a
decision in force that is `likely` or `unsure`. The "Agent filter" menu also lists one confidence or one tag, and
the decisions on the selected units appear above the evidence. A person's decision on a unit replaces the program's.

A person approves each unit they have checked, whether they left it as the program decided or changed it: an
`approve` decision (`unapprove` withdraws it) with the person's name, of the unit as it stands, its members and its
label. Any later merge, unmerge, label or amplitude floor on the unit withdraws the approval. A program never posts an
approval: the app refuses one that carries any of the review fields. A curation with program decisions is finished
when every unit is approved; the export lists who approved each unit.
