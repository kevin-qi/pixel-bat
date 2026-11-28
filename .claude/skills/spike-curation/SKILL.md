---
name: spike-curation
description: Curate Kilosort spike sorts with Claude agents - merge decisions and good/mua/noise/unstable/few labels for every unit, written as an ordinary curation the pixel-bat curation app opens. Use this whenever the user asks to curate, auto-curate, label or merge units of a sort or a set of sessions, to run or re-run the agent or Claude curation, to check a curation against a manual one, or to investigate whether particular units are the same neuron or a mixture, even if they only name a sort folder or a session.
---

# Spike curation by agents

Turns a prepared Kilosort sort into a finished curation: every proposed merge decided, every unit labelled, each
decision carrying its reason. The result is one more curation of the sort (`<sort>/curation/logs/<name>.jsonl`),
the same format a person makes in the curation app, so it is reviewed, amended and exported like any other.

## How it decides

1. **Evidence.** For every open merge group and unlabelled unit: a block of numbers and a figure (waveforms at the
   site positions, amplitude over the session, correlograms), including the fine correlogram around zero and each
   unit's local baseline (what its correlogram with neighbouring, mostly different, cells looks like). No position
   data: curation is blind to where the animal was, so a cell's firing fields can never bias a merge.
2. **Unproposed pairs.** Every neighbouring pair is searched for an empty correlogram centre with enough expected
   pairs; those nobody proposed become items too, so a merge is not missed because the sorter never suggested it.
3. **Fragment rule.** A small piece beside a large unit (at most a tenth of it, under 1000 spikes) stays apart
   unless the timing clearly says one neuron, and is labelled few. One reviewer labels the large unit.
4. **Reviewers** (Opus), each starting from different evidence (timing; waveform and session; the whole case argued
   both ways). A group gets two, and the third only when those differ. A single unit gets one, and two more when it
   departs from the proposal, is unsure, or the unit was proposed mua. A confident majority stands.
5. **Merge check.** A merge that adds more than 5 points of foreign spikes to its cleanest piece is not accepted
   from reviewers; it goes to the investigator.
6. **Unsettled items.** Where a merge of two substantial units or a good-or-mua call is at stake, and for groups of
   more than five units, an **investigator** (Fable) runs its own analyses with the tools in `scripts/tools/` and
   writes a case report; when it merges, a **challenger** tries to refute it, and if they differ the decision with
   fewer units merged stands, because a wrong merge cannot be undone downstream and a missed one only
   double-counts. Other unsettled items go to one adjudicator.
7. **Apply and repeat.** Decisions are posted to the app as the page posts them; later passes search the units that
   merges made for further unproposed pairs, until nothing is open.

The rules the agents follow are `references/rules.md`; the playbook for hard cases is `references/hard_cases.md`.
Read both before changing either, or before judging a case yourself.

## Running it

A sort must be prepared first (`pixelbat-curate prepare SORT`; `curation/cache` exists). Then, per sort:

    .claude/skills/spike-curation/scripts/curate.sh SORT CURATION OUT CAP

- `SORT`: the Kilosort output folder.
- `CURATION`: a new name, by convention `claude_<yymmdd>` (a second run the same day: `claude_<yymmdd>_2`). The
  script refuses a name that exists. Never write into or replace an existing curation: other people's decisions and
  recorded checksums depend on a curation only ever growing.
- `OUT`: a results folder for this sort (replies, tokens, case reports). Ask the user where results go if the
  project does not say; in TwinBat it is `/mnt/pool2/scratch/KevinQi/TwinBat/llm_curation_v2/<session>_probe<N>`.
- `CAP`: weighted tokens in millions beyond which no new pass starts (weighted = input + 1.25 cache writes + 0.1
  cache reads + 5 output). A 40 min, 1300-unit sort took 6.6M with reviewers only; allow 12 with investigators.

It runs for roughly an hour per sort, so start it in the background and wait for it to finish; it prints one line
per stage. A stopped run resumes when started again with the same arguments: saved replies are reused. Sorts are
run one after another (one app serves them all). Before a batch of many sorts, run one, report its cost and result
to the user, and get their go for the rest.

## Reporting

When a run ends, tell the user in plain words: units before and after, how many merged, the labels, how many items
went to the fragment rule, the majority and the investigator, the weighted tokens, and where to look:
- in the curation app, open the sort and pick the new curation; the filter "not settled by reviewers at once" lists the
  decisions worth a person's eye, and each unit shows the agents' reason;
- the case reports of the hard cases: `OUT/pass*/cases/<item>/report.md` and `challenge.md`, with their figures.

Against a manual curation of the same sort: `python scripts/compare.py SORT MANUAL_CURATION OUT` writes
`OUT/compare.md` (label agreement, merge agreement, every disagreement with its evidence and reason). A manual
curation is another opinion, not ground truth: report disagreements, and separate fragment merges from merges of
two substantial units, which are the ones that matter.

## Investigating particular units by hand

When the user asks whether specific units are one neuron, or whether a unit is a mixture, use the tools directly
(run with the repository's `.venv/bin/python`; each prints numbers and saves a figure):

    scripts/tools/ccg.py SORT A B REACH_MS BIN_MS OUT.png      # fine or wide cross-correlogram with chance level
    scripts/tools/neighbours.py SORT A RADIUS_UM               # control: A against its neighbours, mostly other cells
    scripts/tools/timecourse.py SORT "A B" BLOCK_MIN OUT.png   # rate and amplitude over the session
    scripts/tools/mixture.py SORT A OUT.png                    # one unit cut in two and the halves tested

Follow `references/hard_cases.md` for which to run, always with a control from the same recording, and answer with
the numbers.

## What it does not do

- It does not split a unit that holds two neurons; such a unit is labelled mua with "mixture" in its reason.
- It does not see or use position data, and must not be given any.
- It does not sign a curation off for a dataset; a person decides which curation an experiment uses.
