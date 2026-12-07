---
name: spike-curation
description: Curate Kilosort spike sorts with Claude agents - merge decisions and good/mua/noise/unstable/few labels for every unit, written as an ordinary curation the pixel-bat curation app opens. Use this whenever the user asks to curate, auto-curate, label or merge units of a sort or a set of sessions, to run or re-run the agent or Claude curation, to check a curation against a manual one, or to investigate whether particular units are the same neuron or a mixture, even if they only name a sort folder or a session.
---

# Spike curation by agents

Turns a prepared Kilosort sort into a finished curation: every proposed merge decided, every unit labelled, each
decision carrying its reason. The result is the sort's curation (`<sort>/curation/logs/<name>.jsonl`), the same
format a person makes in the curation app, so it is reviewed, amended and exported like any other. A sort has one
curation: others are kept in `<sort>/curation/backup/`.

## How it decides

1. **Evidence.** For every open merge group and unlabelled unit: a block of numbers and a figure (waveforms at the
   site positions, amplitude over the session, correlograms), with the raw correlogram counts around zero. No
   position data: curation is blind to where the animal was, so firing fields can never bias a merge.
2. **Unproposed pairs.** Every neighbouring pair is searched for an empty correlogram centre; those nobody proposed
   become items too, so a merge is not missed because the sorter never suggested it.
3. **Three reviewers** (Opus). Every item is read by a reviewer with the full evidence and by a blinded second, who
   sees the same figure and numbers without what the sorter or any tool proposed, units in another order. Groups of
   two or more substantial units (1000 spikes) always get a second blinded reviewer; other items get one when the
   first two differ or are unsure. A majority stands when at least two of it are unsure of none of its decisions.
4. **Unsettled items.** Groups of substantial units go to an **investigator** (Opus; Fable when the user has Fable usage) that runs its own analyses with
   the tools in `scripts/tools/` and writes a case report; everything else goes to one adjudicator (same model as the investigator).
5. **Apply and repeat.** Every merge, label and keep-apart is posted to the app as the page posts them, with its
   confidence (sure, likely, unsure: the least sure of the agents that made it), tags, votes and reason, by the
   convention of `pixelbat/curation/AGENTS.md`; a part some reviewer decided otherwise is also tagged
   `reviewers split`, and every set of units left apart is a keep-apart tagged `possible oversplit`. Later passes
   label merged units and search them for further unproposed pairs.
6. **Scan.** After at most 8 passes the curation is checked without agents: neighbouring units (peaks within 60 um)
   with an empty correlogram centre between them that no decision keeps apart, and possible pairs the app proposed
   only after the last pass, are kept apart as `possible oversplit` (unsure). A good unit over 20% foreign spikes
   with at least 10 refractory pairs expected is relabelled mua (`over foreign limit`). Every label is checked against the
   evidence rules (`scripts/grading.py`) and, where they doubt it, labelled again as it is with the doubt's level, tags
   and numbers. A unit left unlabelled or a proposed group left open fails the run. Everything is also listed in
   `OUT/summary.json`.

**Evidence rules** (`scripts/grading.py`): only a well-measured refractory period makes a decision sure; anything
resting on waveform shape, stability, a sorter's or Bombcell's test is at most likely, so a person sees it. A decision
the reviewers did not settle (investigator, adjudicator) is at most likely. Labels:
- good: unsure when the 95% interval of its foreign spikes (exact Poisson on the refractory pairs) reaches over 20%
  (`few pairs`, `over foreign limit`), presence under 0.5 or an amplitude third outside 0.7-1.4; likely when Bombcell
  failed a shape test or proposed noise (`shape test overruled`) or proposed anything else (`bombcell disagrees`).
- mua: unsure when the interval reaches 20% or below (`few pairs`, `under foreign limit`: mua from something else).
- noise: likely (`waveform shape`), unsure when Bombcell did not propose noise (`shape test overruled`).
- unstable: likely by the presence or amplitude rule it breaks (`presence`, `amplitude stability`), unsure by the one
  it does not; few: sure (a count).
Groupings, per pair of the item: merged with no testable centre (`timing untestable`, likely), a centre/flank of 0.2-0.5
(`partial notch`, likely) or over 0.5 (`spikes at centre`, unsure); kept apart with footprints alike (r >= 0.85) and an
untested centre (likely) or a centre/flank of at most 0.5 (`empty centre`, unsure).
A grouping that cannot change which units are good is sure whatever else, tagged why: a merge of a `small piece` (all
parts but the largest at most 10% of the spikes, under the 20% foreign spikes a good unit may hold), a merge with `no
good at stake` (no part good on its own, 500 spikes and foreign spikes not surely over 20%, and the merged unit not
good), and units kept apart of which fewer than two are good (`no good at stake`).

The rules the agents follow are `references/rules.md`; the playbook for hard cases is `references/hard_cases.md`.
Read both before changing either, or before judging a case yourself.

## Running it

A sort must be prepared first (`pixelbat-curate prepare SORT`; `curation/cache` exists). Then, per sort:

    .claude/skills/spike-curation/scripts/curate.sh SORT CURATION OUT CAP

- `SORT`: the Kilosort output folder.
- `CURATION`: its name, by convention `claude_<yymmdd>`. The script refuses a sort that already has a curation in
  `curation/logs/`. Never write into, replace or move an existing curation yourself: which curation a sort keeps is
  its owner's decision, and they move the old one (its log and `phy/<name>/` export) to `curation/backup/` first.
- `OUT`: a results folder for this sort (replies, tokens, case reports). Ask the user where results go if the
  project does not say; in TwinBat it is `/mnt/pool2/scratch/KevinQi/TwinBat/llm_curation_v2/<session>_probe<N>`.
- `CAP`: weighted tokens in millions beyond which no new pass starts (weighted = input + 1.25 cache writes + 0.1
  cache reads + 5 output). A 42 min, 1300-unit sort took 9.9M (6.7M in the first pass); allow 15, more for a long
  session: the cap only stops a new pass from starting.

It runs for roughly an hour per sort, so start it in the background and wait for it to finish; it prints one line
per stage. A stopped run resumes when started again with the same arguments: saved replies are reused. Sorts are
run one after another (one app serves them all). Before a batch of many sorts, run one, report its cost and result
to the user, and get their go for the rest.

## Reporting

When a run ends, tell the user in plain words: units before and after, how many merged, the labels, how many items
went to the fragment rule, the majority and the investigator, the weighted tokens, and where to look:
- in the curation app, open the new curation itself: it opens on "not sure", every decision that is not sure (`e`
  next, a label or merge replaces it, `c` approves a unit once checked; "approve all sure" approves at once every unit whose
  decisions are all sure, and the curation is finished when every unit is approved); the "Agent filter" menu also lists one confidence or one tag
  (`possible oversplit`, `reviewers split`, the rule tags of `references/rules.md`). The reviewer's decisions are
  appended under their own name, so the agents' are still in the log;
- the case reports of the hard cases: `OUT/pass*/cases/<item>/report.md`, with their figures.

Against a manual curation of the same sort: `python scripts/compare.py SORT MANUAL_CURATION CURATION OUT` writes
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

## What is known about its quality

One session has been judged (14446_260707, Kilosort 2.5, 2026-11-28), against an earlier three-reviewer run of the
same sort, by two independent referees working from the spike data. Where the two runs differed, this design's merges
of substantial units were right in 12 cases, wrong in none and undeterminable in 5; among small pieces it was right in
13 (5 of them the same spikes detected by two templates), wrong in 3 and undeterminable in 12. So it removes double
counts well, and it also merges some pairs the data cannot decide. Tell the user both when reporting a run.

## What it does not do

- It does not split a unit that holds two neurons; such a unit is labelled mua with "mixture" in its reason.
- It does not remove duplicate spikes: a merge keeps every spike, including both copies of one that two templates
  detected. That is by design (dropping spikes cannot be undone); an analysis deduplicates where it needs to.
- It does not see or use position data, and must not be given any.
- It does not sign a curation off for a dataset; a person decides which curation an experiment uses.
