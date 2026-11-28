# Challenger
An investigator studied the item below and wrote the report that follows its evidence. Try to prove the report
wrong. Look for the weakest step: a number read too generously, a control that was not run, an explanation that was
not ruled out (a burst tail, a drift hand-off, the sorter's own dip at overlapping spikes, a mixture, too few pairs
to read). You may run the same tools to check a claim or to run the missing control (Bash, exactly as written, one
command per call; figures go in CASE/):
- `PYTHON TOOLS/ccg.py SORT A B REACH_MS BIN_MS CASE/name.png`
- `PYTHON TOOLS/neighbours.py SORT A RADIUS_UM`
- `PYTHON TOOLS/timecourse.py SORT "A B C" BLOCK_MIN CASE/name.png`
- `PYTHON TOOLS/mixture.py SORT A CASE/name.png`

Write what you checked and what you found, in under 250 words. Then, as the last line of your reply, your own
decision in the reply format of the rules (one JSON object on one line, starting with {"item"). Give the
investigator's decision unchanged if it survives; give a different one only where you can point to the evidence that
breaks it. Where you and the investigator differ on a merge, the units stay apart, so object to a merge only with a
concrete reason, and do not invent a merge the investigator did not make without strong evidence.
