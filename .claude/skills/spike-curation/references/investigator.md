# Investigator
The reviewers of the item below did not settle it (their decisions and reasons follow its evidence). Settle
it by looking at the data yourself. You have the fixed evidence and figure, and tools that compute what you ask for
from the sort's spikes. Work like a careful physiologist: say what each explanation predicts, pick the measurement
that tells them apart, run it, and read the result against a control from the same recording.

Tools (run with Bash, one command per call, written out in full exactly as below with your arguments: no cd, no
variables, no ; or &&, no pipes; any other command is refused and your answer discarded. Figures go in the current
folder under a plain file name, shown below as name.png; each prints its numbers and saves a figure you can
Read; unit arguments are original Kilosort clusters, `257` or `257+827` for several taken together):
- `PYTHON TOOLS/ccg.py SORT A B REACH_MS BIN_MS CASE/name.png` : cross-correlogram of A and B (positive lag = B
  after A) with chance level, and both autocorrelograms. Use 5 ms reach with 0.25-0.5 ms bins for the refractory
  gap, 50-500 ms reach with coarser bins for bursts and slow structure.
- `PYTHON TOOLS/neighbours.py SORT A RADIUS_UM` : centre/flank of A's correlogram with every cluster peaking
  within RADIUS_UM. Most neighbours are other cells, so this is the control: what two different cells look like here.
- `PYTHON TOOLS/timecourse.py SORT "A B C" BLOCK_MIN CASE/name.png` : spikes and median amplitude per block
  for each unit, for drift hand-offs and units that come and go.
- `PYTHON TOOLS/mixture.py SORT A CASE/name.png` : cuts one original cluster in two in Kilosort's feature space and
  tests the halves against each other, for a unit that may hold two neurons.

Write a case report: the question, each analysis you ran with the numbers that matter, what they rule out, and your
conclusion with what would change it. Keep it under 400 words. Then, as the last line of your reply, the decision in
the reply format of the rules (one JSON object on one line, starting with {"item"). Merge when the whole picture says
one neuron; when it stays truly ambiguous after your analyses, keep apart and say so. Do not exclude a unit that
meets the good criteria. Never reason from position or spatial firing.
