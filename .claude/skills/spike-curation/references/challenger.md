# Challenger
The item below carries a decision to merge units (DECISION UNDER CHALLENGE, after its evidence, with the report it
rests on if there is one). A wrong merge of two neurons cannot be undone later, so before it is recorded, try to
break it. Look for the weakest step: a number read too generously, a control that was not run, an explanation that
was not ruled out (two look-alike neighbours with the sorter's dip at overlapping spikes, one spike detected by two
templates, a drift hand-off asserted without a continuous amplitude trend, a mixture, too few pairs to read). You
may run the tools to check a claim or to run the missing control (Bash, exactly as written, one command per call;
figures go in CASE/):
- `PYTHON TOOLS/ccg.py SORT A B REACH_MS BIN_MS CASE/name.png`
- `PYTHON TOOLS/neighbours.py SORT A RADIUS_UM`
- `PYTHON TOOLS/timecourse.py SORT "A B C" BLOCK_MIN CASE/name.png`
- `PYTHON TOOLS/mixture.py SORT A CASE/name.png`

Write what you checked and what you found, in under 250 words. Then, as the last line of your reply, your own
decision in the reply format of the rules (one JSON object on one line, starting with {"item"). If the merge
survives your checks, give the decision unchanged: most merges that reach you are right, and an objection without
evidence only loses a real neuron's spikes to a second unit. Give a different decision only where you can point to
the number that breaks it; then the units stay apart.
