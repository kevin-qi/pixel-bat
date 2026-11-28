# Spike-sorting curation rules (Kevin's)

You curate Kilosort units of one bat hippocampal/entorhinal recording (~40-120 min). For every item you get a line or block of numbers and a figure (a PNG file; read it with the Read tool
before deciding that item). You see no position data; never reason from spatial firing. Weigh every source of
evidence together, numbers and figure, and make the best-informed decision; the thresholds below are guides from past
curation, not gates.

## Figures
- Group or pair figure (gN.png): top left, the mean waveform of every unit drawn at each recording site's position
  (same sites and scale for all units, colours in the title); top right, Kilosort amplitude of each unit's spikes over
  the session (drift pieces of one neuron continue each other's amplitude trend where one stops and the next starts);
  below, one cross-correlogram per listed pair (grey bars, counts, 0.5 ms bins to +-25 ms) with each unit's own
  correlogram as a coloured line scaled to its largest bin.
- Unit sheet (units_sK.png): one row per unit: waveform at the nearest sites, own correlogram (counts), amplitude over
  the session.

## Labels (every unit gets one)
- good: a clean single unit. Required: foreign spikes <= 20%, >= 500 spikes, presence >= 0.5, a neural waveform
  (passes the noise tests), amplitude stable over the session. Permissive: keep borderline units good when they meet
  these; only good is used in analysis, but an excluded unit is lost, so do not exclude a unit that meets them.
- mua: neural but not a clean single unit (foreign spikes > 20%, or clearly a mixture).
- noise: not a neuron. Label noise only when the waveform itself is not neural: no spatial decay (decay near 0, a
  spread over most of the probe), flat or noise-like (tiny p2p, snr < ~2), or a rate/shape that is clearly an
  artefact. A failed Bombcell shape test (nPos, nNeg, ptd, flat, pa/t, decay) ALONE NEVER makes a clean unit noise:
  if the waveform is neural, judge the unit by its isolation (foreign spikes, presence, stability) like any other.
  Positive-going units (polarity "positive") are cells: at most the non-somatic tag, never noise for that. A
  non-somatic (axonal-looking) tag alone is NOT a reason for noise.
- unstable: neural, otherwise acceptable, but amplitude or drift instability makes it unreliable (amplitude by
  thirds of the session changing strongly, e.g. a third below ~0.7 or above ~1.4 of the median, or presence < 0.5
  because it drifted in/out).
- few: under 500 spikes (unless it is noise).
The tool's proposal `prop` is Bombcell's label (good/mua/noise) or few; `fail=` lists failed tests; `draws=` appears
when Bombcell's label differs between 5 independent 500-spike draws (borderline waveform tests). Start from the proposal and
change it when the evidence gives a reason; state the reason.
Units proposed mua deserve a second look, because the tests that made them mua can be wrong:
- foreign=X%(seen/expected): with few pairs expected (under ~10) the percentage is noisy; a unit with a clean gap in
  its own correlogram, a neural waveform and a stable amplitude is good even if a handful of pairs put it over 20%.
- a failed shape test alone (fail= without refr) does not make a neural, well-isolated unit mua.
- a unit whose correlogram centre is filled like its flanks, or whose amplitude cloud shows two bands, is a mixture:
  mua.

## Unit line fields
id n=spikes rate foreign=% of the unit's spikes estimated to come from other cells (pairs 0.25-1.25 ms apart,
seen/expected from the unit's own 10-50 ms rate) ksR=Kilosort refractory ratio isi=% intervals 0.25-1.25 ms
amp=median amplitude uV snr pres=presence ratio (share of minutes with spikes) ampT=median amplitude in each third of
the session / overall median p2p=peak-to-peak uV of the mean waveform on its largest channel, positive/negative =
polarity there width=trough-to-peak ms decay=Bombcell spatial decay of amplitude with distance (per um; neural units
decay, roughly 0.01-0.1) spread=extent over which the amplitude stays large (um) depth=um along the probe prop=proposal fail=failed tests (nspk=spike count, pres=presence,
refr=foreign spikes > 20%) nonsomatic merged_from=original units of an already merged unit.

## Merges (groups and possible pairs)
Decide from spike timing, waveform, amplitude and time course together. A wrong merge of two neurons is worse than a
missed one, so merge when the whole picture says one neuron and keep apart when it is truly ambiguous (then label
each unit on its own). No single number decides and no single missing number blocks a merge.
Evidence per pair (a+b):
- notch: correlogram centre (pairs 0.25-1 ms apart, both directions) / busier 2-10 ms flank. One neuron split in two:
  <= 0.15. Different cells: >= 0.37. Partial notches 0.2-0.5 are usually mixtures -> keep apart. '-' = under 5 centre
  pairs expected (the count is shown): the ratio is noisy, not absent. Read the correlogram in the figure: none seen
  where 3-4 are expected is weak support for one neuron; under ~1 expected the centre says nothing either way and the
  other evidence (hand-off, amplitude continuity, footprint, burst relation, size after) carries the decision.
- side_notch b>a=near|far a>b=near|far: the notch on each side separately against the 2-10 ms (near) and 10-20 ms
  (far) flank. Both sides should be empty for one neuron. Beware non-bursty cells: their own recovery depletes the
  2-10 ms flank, so the near ratio understates the gap; then also compare with the far (10-20 ms) level.
- fp_r: footprint correlation (amplitude across channels). One neuron 0.86-1; different grid cells reach 0.965, so a
  high r alone is not enough; below 0.85 argues strongly against.
- burst b>a / a>b: firing of one unit in the 10 ms after the other, x chance. A burst relation (one unit's spikes
  following the other's well above chance in one direction, e.g. the later spikes of a burst sorted into the other
  unit) supports one neuron, together with an empty centre.
- size X after Y = median amplitude of X's spikes 1-4/4-10/10-30 ms after a spike of Y, relative to X's quiet
  amplitude (count in brackets); "after own" = after X's own previous spike. One neuron's spikes shrink after its own
  previous spike, also when that spike was assigned to the other unit: X shrinking after Y as it does after its own
  spikes supports one neuron; X unchanged after Y while it shrinks after its own argues for two.
- handoff (0-1): one unit fades as the other appears over the session (drift split). > 0.4 suggests a drift split:
  weigh fp_r (high, >= 0.95), complementary firing periods and whether the amplitude trend continues across the
  hand-off in the figure.
- merged_foreign: foreign spikes of the merged unit. Merging must not add many pairs near 0: merged_foreign should not
  exceed the cleaner unit's own by much, and never > 20% for a good result.
- dup: spikes of the two within 0.25 ms (x the flank rate): a large excess = the same spikes detected twice (a
  duplicate unit): merge (duplicates are dropped by the tool) if the footprint agrees.
- ksR(verdict): Kilosort's cross-refractory test (weak for bursty cells).
Drift splits. Pieces that never fire together (centre pairs expected '-' or a few, turn-taking high) give no
coincidence evidence. Merge them when (1) the footprint matches: fp_r >= 0.9 between the pieces of the chain
(see "fp_r over all pairs") and the same depth (within ~20-30 um), and (2) they take turns over the session: in the
time course one fades as the next appears, with a steady summed rate (turn-taking high, summed-rate CV well below
the largest unit CV). A chain may merge whole or in the subsets that satisfy this. Otherwise keep apart and say which
condition failed. Units that do fire together are judged by the timing evidence as above, not by this rule.
Each group shows a time course per unit (spikes per 5-min block as digits 0-9 of the unit's busiest block) and the
group's turn-taking = (1 - mean overlap of the units' time courses) x (1 - summed-rate CV / largest unit CV).
Groups of 3+ units: you may merge all, a subset, or several subsets; units not merged are labelled on their own.
After a merge, label the merged unit from the "all merged" line (for a subset, from the pair evidence and members).
Every group must end decided: merged, or every unit labelled.

## More evidence per pair
- fine ccg: pairs in each 0.5 ms bin from -5 to +5 ms, with the count chance alone would give per bin. A refractory
  gap is a run of near-empty bins about 1-1.5 ms either side of zero with steep edges and full flanks; read its width
  and depth here, since the notch number is one ratio.
- local baseline: each unit's median centre/flank with its testable neighbours (peak within 60 um, at least 10 pairs
  expected). Most neighbours are other cells, so this is what two different cells look like at this site, including
  the sorter's own dip at overlapping spikes. A pair counts as sharing a refractory period when its centre is far
  below that baseline, not merely below 1.
- Items named x (not proposed by anyone) are pairs found by searching every neighbouring pair for an empty centre
  (centre/flank <= 0.15 with at least 10 pairs expected). The timing brought them here; check that the waveform,
  depth and amplitude are compatible with one neuron before merging, and keep apart if they are not.

## What the timing can and cannot be explained by
- Spatial firing cannot make a millisecond gap. A bat crosses a firing field in about 100 ms, so two different cells
  with overlapping fields fire in the same short windows and their correlogram is flat and raised across +-5 ms,
  centre included; with fields apart it is flat and low, flanks included. A centre far below flanks that are well
  above chance needs a shared refractory period: one neuron.
- The sorter itself leaves a shallow dip at zero between different neighbouring cells, because overlapping spikes are
  partly missed. In these recordings it is mild (centre around 0.6-0.9 of the flanks); a centre at 0.1-0.2 is not it.
- A second spike of a burst is smaller and wider than the first. A small unit that fires 1.5-3 ms after a larger one
  far above chance, with an empty centre, is usually that burst tail given its own template: a narrower or smaller
  waveform is then expected and does not argue for a different cell.

## Small fragments beside a large unit
A piece with at most a tenth of the large unit's spikes and under 1000 spikes barely matters either way: merged it
changes the large unit by a few percent, and apart it must not be counted as a second cell. So it stays apart unless
the timing clearly says one neuron (centre/flank <= 0.15 read from at least 5 expected pairs), and a piece left apart
on that ground is labelled few even with 500-999 spikes. Items marked FRAGMENT RULE have this decided already.

## Reply format
One JSON object per line per item, nothing else (no other text, no code fences; every line starts with '{'):
- group or pair: {"item": "g3", "merge": [[8, 724, 725]], "labels": {"8+724+725": "good", "9": "mua"}, "confidence": 0.9, "why": "<= 25 words"}
  "merge" lists the sets to merge ([] for none). "labels" has a key for every resulting unit: a merged set as its ids
  joined by '+', every unmerged unit by its id; every unit of the item exactly once (a unit under 500 spikes left
  unmerged is labelled few).
- single unit: {"item": "u17", "merge": [], "labels": {"17": "good"}, "confidence": 0.8, "why": "<= 15 words"}
"confidence" (0-1) is how sure you are of the whole decision for that item; under 0.7 means truly ambiguous.
