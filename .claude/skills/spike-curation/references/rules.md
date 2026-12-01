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
refr=foreign spikes > 20%) nonsomatic merged_from=original units of an already merged unit label=the label the unit
already carries from an earlier pass (it is kept unless the unit is merged; decide only the merge, and give that label).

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
  duplicate unit): merge if the footprint agrees (in these sorts a merged unit keeps both copies of such spikes).
- ksR(verdict): Kilosort's cross-refractory test (weak for bursty cells).
- fine ccg: the raw spike-pair counts of the pair's correlogram in 0.5 ms bins from -5 to +5 ms, with the count
  chance alone would give per bin: the numbers behind the plot around zero.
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
Items named x were proposed by nobody: they are neighbouring pairs found by searching for an empty correlogram centre
(centre/flank <= 0.15 with at least 10 pairs expected); their header says how many pairs were searched. Judge them
like any other pair, from all the evidence.
A line FIGURE in an item's text says which of its units and pairs the figure does not draw.

## Reply format
One JSON object per line per item, each line starting with {"item" (no code fences):
- group or pair: {"item": "g3", "merge": [[8, 724, 725]], "labels": {"8+724+725": "good", "9": "mua"},
  "confidence": {"grouping": "sure", "8+724+725": "likely", "9": "sure"}, "tags": {"grouping": [], "8+724+725": ["presence"], "9": []}, "why": "<= 25 words"}
  "merge" lists the sets to merge ([] for none). "labels" has a key for every resulting unit: a merged set as its ids
  joined by '+', every unmerged unit by its id; every unit of the item exactly once (a unit under 500 spikes left
  unmerged is labelled few).
- single unit: {"item": "u17", "merge": [], "labels": {"17": "good"}, "confidence": {"17": "sure"}, "tags": {"17": []}, "why": "<= 15 words"}
"confidence" and "tags" have a key for every key of "labels" (that unit's label) and, for a group or pair, "grouping"
(which units are merged and which kept apart). Confidence of each decision:
- sure: the evidence decides it; a careful person would decide the same without looking further.
- likely: the best reading of the evidence, which leaves real room for the other answer.
- unsure: the evidence does not decide it (truly ambiguous); you chose the safe default (keep apart, the permissive label).
Tags name what a person checking the decision should look at; give every one that applies, [] when none:
- timing untestable (grouping): decided without coincidence evidence (notch '-', or under ~1 centre pair expected).
- partial notch (grouping): a centre/flank between 0.2 and 0.5 between units of the item.
- small piece (grouping): a piece of at most ~10% of a larger unit's spikes, merged or left apart.
- drift chain (grouping): merged by footprint and turn-taking, without timing evidence.
- duplicate spikes (grouping): merged as the same spikes detected by two templates.
- mixture (label): mua because the unit holds two neurons.
- presence (label): the label rests on the presence ratio.
- amplitude stability (label): the label rests on the amplitude over the session.
- few pairs (label): the label rests on a foreign-spike estimate from under ~10 pairs expected.
- shape test overruled (label): a failed Bombcell shape test was overruled.
The final scan adds its own tags from the evidence rules (SKILL.md): few pairs, over foreign limit, under foreign
limit, bombcell disagrees, waveform shape, spikes at centre, empty centre.
