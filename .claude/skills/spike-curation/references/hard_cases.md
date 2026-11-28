# Hard cases: what each is and how to settle it

Every test below is read against a control from the same recording. `neighbours.py` on the larger unit gives it: the
centre test of that unit with each neighbour, and the medians over all testable neighbours and over the look-alikes
(footprint r >= 0.9). The pair in question must sit far below the look-alike median to count as sharing a refractory
period.

**Burst tail or double detection.** A small unit beside a large one, firing 1.5-3 ms after it far above chance.
Predicts: an empty centre between them on both sides, a peak just after it on one side, the large unit's spikes
shrinking after the small one's as after its own. Run `ccg.py` at 5 ms / 0.25 ms. A smaller, wider waveform is
expected and is no objection. A peak at a fixed lag under 0.25 ms instead is one spike detected by both templates:
also the same neuron (the merged unit keeps both copies; say how many). Against one neuron: a centre as full as the
look-alike neighbours'.

**Drift hand-off.** Pieces that take turns, so the centre cannot be read. Run `timecourse.py` with 1-2 min blocks:
one neuron shows one piece fading as the next appears in the same minutes, the amplitude trend running on across the
hand-off without a step, and a summed rate steadier than either piece. Then check `ccg.py` at 50 ms / 2 ms around the
hand-off for whatever coincidences exist. Against: both firing fully in the same blocks, a step in amplitude, a
different depth, pieces that are simply active in different parts of the session without a gradual exchange. Different
cells take turns by chance in several percent of pairs, so the continuity must be seen, not inferred from a score.

**Sparse pair.** Under about 5 centre pairs expected by both estimates. Widen the view: `ccg.py` at 50 ms for a burst
relation; `timecourse.py` for a hand-off. If nothing positive speaks, keep apart.

**Look-alike neighbours.** Two cells with footprint r of 0.95 or more can show a centre at 0.2-0.6 of their flanks
from the sorter's dip alone. Compare the pair with the look-alike median from `neighbours.py`, and read the gap's
shape in `ccg.py` at 5 ms / 0.25 ms: a refractory gap is empty to about 1-1.5 ms on both sides and recovers gradually
like each unit's own correlogram; the sorter's dip is shallow, narrow (under about 0.5 ms) and symmetric.

**Possible mixture.** A unit over the foreign-spike limit beyond chance, or whose amplitude shows two bands. Run
`mixture.py`: two neurons give two components with each half cleaner than the whole and a between-halves centre near
what unrelated cells show; one neuron gives halves sharing a refractory gap (between-halves seen/expected near 0),
whatever the fit prefers. A real mixture is labelled mua with "mixture" in the reason (it cannot be split yet).

**Two substantial units, partial gap (0.2-0.5).** One neuron with foreign spikes in one piece, or two look-alike
cells. Use the look-alike control and the gap's shape as above, and check whether merging adds pairs near zero to the
cleaner unit (merged_foreign against each piece's own). Unresolved: keep apart.

**Large groups.** The evidence lists only some pairs. Work out the structure first: `timecourse.py` on all units to
see which take turns and which co-fire, then `ccg.py` for each pair you would merge. Merge only sets in which every
unit is tied to the rest by evidence you have seen.
