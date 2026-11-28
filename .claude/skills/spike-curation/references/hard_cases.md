# Hard cases: what each is and how to settle it

**Burst tail.** A small unit beside a large one; the small one fires 1.5-3 ms after the large one far above chance.
Predicts: an empty centre between them, a peak just after it on one side, the large unit's spikes shrinking after
the small one as after its own. Run `ccg.py` at 5 ms / 0.5 ms. A smaller, wider waveform is expected here and is no
objection. Against it: a centre as full as the flanks.

**Drift hand-off.** Pieces that take turns over the session, so they almost never fire together and the centre says
nothing. Run `timecourse.py`: one neuron shows one piece fading as the next appears with the amplitude trend running
on across the hand-off and a steady summed rate. Against it: overlap in time with both firing, a jump in amplitude
at the hand-off, different depth.

**Sparse pair.** Under about 5 pairs expected in the centre. Widen the view before giving up: `ccg.py` at 50 ms for a
burst relation; `timecourse.py` for a hand-off. If nothing speaks, it is ambiguous: keep apart.

**Is the gap real or the sorter's?** Different neighbouring cells show a shallow dip at zero because overlapping
spikes are partly missed. Run `neighbours.py` on the larger unit and compare: the pair in question must sit far below
the bulk of its neighbours to count as a refractory gap.

**Possible mixture.** A unit that fails the refractory test, or whose amplitude shows two bands. Run `mixture.py`:
it cuts the unit in two in feature space and prints each half's own foreign spikes and the centre pairs between the
halves, seen against expected. Two neurons: each half cleaner than the whole, and spikes of one half within 1 ms of
the other about as often as expected. One neuron: the halves share the gap (seen far below expected), however the
cut falls. A real mixture is labelled mua with "mixture" in the reason (it cannot be split yet). A unit whose only
failing is a noisy refractory estimate from few expected pairs is not a mixture.

**Two substantial units, partial notch (0.2-0.5).** The hardest. One neuron with some foreign spikes in one piece,
or two cells with an unusually deep sorter dip. Read the fine correlogram's shape (a refractory gap has steep edges
at about 1-1.5 ms and recovers; a sorter dip is shallow and narrow), check `neighbours.py` for the local baseline,
and check whether merging adds pairs near zero to the cleaner unit. Unresolved: keep apart.
