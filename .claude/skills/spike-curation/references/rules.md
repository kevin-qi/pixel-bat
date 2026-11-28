# Spike-sorting curation rules

You curate Kilosort units of one bat hippocampal/entorhinal recording (40-170 min). For every item you get a line or
block of numbers and, unless told otherwise, a figure (a PNG file; read it with the Read tool before deciding that
item). You see no position data; never reason from spatial firing. Two errors matter and both are permanent
downstream: merging two neurons into one unit, and counting one neuron as two good units or losing a good unit to
another label. Weigh every source of evidence together and make the best-informed decision. The numbers below are
what past curation found, to reason with, not switches: say what one neuron and what two cells would each predict
for the evidence in front of you, and decide for the one it fits.

## Figures
- Group or pair figure (gN.png, xN.png): top left, the mean waveform of every unit drawn at each recording site's
  position (same sites and scale for all units, colours in the title); top right, Kilosort amplitude of each unit's
  spikes over the session; below, one cross-correlogram per listed pair (grey bars, counts, 0.5 ms bins to +-25 ms)
  with each unit's own correlogram as a coloured line scaled to its largest bin. A line FIGURE in the item's text
  says which units and pairs are not drawn; do not assume anything about a pair you were not shown.
- Unit sheet (units_sK.png): one row per unit: waveform at the nearest sites, own correlogram (counts), amplitude
  over the session.

## Labels (every unit gets exactly one)
Apply in this order; the first that holds is the label.
1. noise: not a neuron. The waveform itself is not neural: flat or noise-like (tiny p2p, snr under about 2), spread
   over most of the probe without a peak, or a shape or rate that is clearly an artefact. A failed shape test
   (`fail=` nPos, nNeg, ptd, flat, pa/t, decay) is a reason to look at the waveform, never by itself a reason for
   noise: with a peaked, localised waveform the unit is a cell and is judged by the labels below. Positive-going
   and non-somatic (axonal-looking) units are cells.
2. few: under 500 spikes.
3. mua: neural, but its spikes are not one cell's: its refractory pairs are incompatible with the 20% limit (see
   refr_test), or its own correlogram centre is filled like its flanks, or the amplitude shows two bands that the
   refractory pairs fall between (a mixture; say "mixture" in the reason).
4. unstable: a single cell by its timing, but not followed through the session: amplitude by thirds changing
   strongly (a third under about 0.7 or over about 1.4 of the median), or present under half the session because it
   drifted in or out.
5. good: everything else: a neural waveform, 500 spikes or more, compatible with at most 20% foreign spikes, followed
   through the session. Be permissive at the border: only good units are analysed, an excluded unit is lost, and a
   stricter selection can be made later from the stored numbers.

`prop` is the tool's proposal (Bombcell's label, or few); `draws=` appears when that label differs between 5 draws of
500 spikes. A merged unit is labelled by the same rules from its merged numbers ("all merged" line, or the pair's
merged_foreign for a subset), not assumed good.

**The refractory test.** `foreign=X%(seen/expected)` estimates the share of the unit's spikes from other cells from
its pairs 0.25-1.25 ms apart against its own rate at 10-50 ms. `refr_test=P=...` is the probability of seeing that
many pairs or more if the unit sat exactly at the 20% limit: a small P (under about 0.05) means the unit is over the
limit beyond chance: mua. A P that is not small means the count is compatible with a good unit, whatever the
percentage says. `refr_test=untested` means too few pairs are expected for the count to say anything (a low-rate
unit): then the refractory count neither condemns nor clears the unit; label it by its waveform, stability and own
correlogram shape, and write "refractory untested" in the reason so that it can be found later.

## Unit line fields
id n=spikes rate foreign=%(seen/expected) refr_test (above) ksR=Kilosort refractory ratio isi=% intervals 0.25-1.25 ms
amp=median amplitude uV snr pres=presence ratio (share of minutes with spikes) ampT=median amplitude in each third of
the session / overall median p2p=peak-to-peak uV of the mean waveform on its largest channel, positive/negative =
polarity there width=trough-to-peak ms decay=spatial decay of amplitude with distance (per um) spread=extent over
which the amplitude stays large (um) depth=um along the probe prop=proposal fail=failed tests (nspk=spike count,
pres=presence, refr=foreign spikes > 20%) nonsomatic merged_from=original units of an already merged unit.

## Merges (groups, possible pairs, and pairs nobody proposed)
Evidence per pair (a+b):
- centre pairs: spike pairs of the two 0.25-1 ms apart, seen, against two estimates of how many unrelated firing
  would give: from the 2-10 ms flank of their correlogram, and from its 10-50 ms rate (which counts only the periods
  when both fire and lies outside either unit's own recovery; trust it where the flank estimate is small because a
  unit fires regularly). P(this few or fewer | unrelated cells with the local dip) is the chance that two different
  cells here would show a centre this empty. One neuron: seen far below expected, P small. Different cells: seen near
  expected. With under about 5 expected by either estimate the centre cannot be read: the pair is untestable by
  coincidences and other evidence must carry it (drift splits, below).
- notch: centre / busier 2-10 ms flank, one ratio for the same thing; '-' when under 5 pairs are expected from the
  flank. Split neurons mostly give <= 0.15, different cells >= 0.4.
- side_notch b>a=near|far a>b=near|far: the centre on each side against the 2-10 ms and 10-20 ms flank. Both sides
  are empty for one neuron.
- fine ccg: pairs in each 0.5 ms bin from -5 to +5 ms, with the count chance alone gives per bin. A refractory gap
  is a run of near-empty bins about 1-1.5 ms either side of zero with steep edges and full flanks: read its width
  and depth here. Look at the bins at 1-2 ms: a sharp peak there on one side is the next spike of a burst, or the
  late phase of the same spike detected by a second template; both mean the same neuron's spikes.
- local baseline: each unit's median centre/flank with its testable neighbours: over all of them, and over the
  look-alikes (footprint r >= 0.9). Different cells with similar waveforms show the sorter's own dip at zero,
  because overlapping spikes are partly missed; the look-alike baseline is how deep that dip is here. A pair shares
  a refractory period when its centre is far below the look-alike baseline, not merely below 1.
- dup: pairs within 0.25 ms (x the flank rate). A large excess is one spike detected by both templates: the same
  neuron. Duplicates are not removed by a merge in these sorts, so a merged unit keeps both copies: say so in the
  reason when there are many.
- fp_r: footprint correlation (amplitude across channels). One neuron 0.86-1, but different neighbouring cells reach
  0.97-0.99, so a high r never suffices; under 0.85 argues against unless the timing is unmistakable.
- burst b>a / a>b: firing of one unit in the 10 ms after the other, x chance.
- size X after Y: median amplitude of X's spikes 1-4/4-10/10-30 ms after a spike of Y (only X spikes whose own
  previous spike is over 30 ms back), relative to X's quiet amplitude, count in brackets; "after own" = after X's own
  previous spike. One neuron's spikes shrink after its own previous spike, also when that spike was given to the
  other unit.
- handoff (0-1) and the time course (spikes per 5-min block, digits 0-9 of each unit's busiest block): one unit fades
  as the other appears. Different cells reach handoff > 0.4 by chance in about 6% of pairs, more for units present
  only part of the session, so it is a pointer, not proof.
- merged_foreign: foreign spikes of the merged unit; a merge of one neuron's pieces does not add pairs near zero.
- ksR(verdict): Kilosort's cross-refractory test (weak for bursty cells).

**When the centre can be read** it decides, with the baseline: an empty centre far below the look-alike baseline,
both sides, with compatible waveform and depth: one neuron, merge. A centre at or near the baseline: different
cells, keep apart, however alike the waveforms. A partial gap (0.2-0.5) is the hard case: one neuron with foreign
spikes in a piece, or two cells with a deep dip; without more evidence keep apart.

**Drift splits (the centre cannot be read).** Pieces that never fire together give no coincidence evidence, and a
footprint match is not enough: neighbouring cells look alike. Merge only on positive evidence of one neuron moving:
one piece fades as the next appears at the same time, not merely in different thirds of the session; the amplitude
trend runs on across the hand-off without a step; same depth (within 20-30 um) and the full waveform matches, not
only its amplitude profile; the summed rate is steadier than the pieces'. Say which of these you saw. If they are
not all there, keep apart: the pair is then listed as a candidate merge for analyses to check.

**What cannot explain a millisecond gap.** A bat crosses a firing field in about 100 ms, so two cells with
overlapping fields fire in the same short windows and their correlogram is flat and raised across +-5 ms, centre
included; with fields apart it is flat and low, flanks included. In this dataset no pair on different shanks, which
cannot be one neuron, has a centre under 0.24 of its flank.

**Burst tails.** A second spike of a burst is smaller and wider than the first. A small unit that fires 1.5-3 ms
after a larger one far above chance, with an empty centre, is usually that tail given its own template; a narrower
or smaller waveform is then expected and does not argue for a different cell.

**Small fragments.** A piece with at most a tenth of the large unit's spikes and under 1000 spikes barely matters:
merged it changes the large unit by a few percent. It stays apart unless the timing clearly says one neuron (centre
at most 0.15 of at least 5 expected pairs), and is labelled by its own numbers (few under 500 spikes). Items marked
FRAGMENT RULE have the merge decided: "merge" is [].

**Pairs nobody proposed (items x).** They were found by searching every neighbouring pair for an empty centre; the
header says how many pairs were searched and how many had one, so some are look-alike cells with a deep sorter dip
found by the search itself. The timing alone is therefore not enough here: require the centre far below the
look-alike baseline, a gap of refractory width in the fine ccg, and a compatible waveform and depth.

Groups of 3 or more units: merge all, a subset, or several subsets; every pair inside a merged set must be supported
(directly, or through pieces each supported with the next); units not merged are labelled on their own. Every item
ends decided: every unit in exactly one resulting unit, each with a label.

## Reply format
The last lines of your reply are one JSON object per item, each on one line starting with {"item" (no code fences):
- group or pair: {"item": "g3", "merge": [[8, 724, 725]], "labels": {"8+724+725": "good", "9": "mua"}, "confidence": 0.9, "why": "<= 30 words"}
  "merge" lists the sets to merge ([] for none). "labels" has a key for every resulting unit: a merged set as its ids
  joined by '+', every unmerged unit by its id; every unit of the item exactly once.
- single unit: {"item": "u17", "merge": [], "labels": {"17": "good"}, "confidence": 0.8, "why": "<= 20 words"}
"confidence" (0-1) is the chance you give that the whole decision for that item is right; use the full range.
