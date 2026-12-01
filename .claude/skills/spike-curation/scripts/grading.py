"""Most a decision can be trusted from its evidence alone: only a well-measured refractory period makes a label or a
grouping sure; whatever rests on shape, stability or a sorter's test is at most likely."""
import numpy as np
from scipy.stats import chi2

LEVELS = ['unsure', 'likely', 'sure']  # least sure first (pixelbat/curation/AGENTS.md)
SHAPE_TESTS = {'num_positive_peaks', 'num_negative_peaks', 'peak_to_trough_duration', 'waveform_baseline_flatness',
               'peak_after_to_trough_ratio', 'exp_decay'}  # Bombcell's waveform tests (thresholds.json)


def least(levels):
    """The least sure of confidence levels."""
    return min(levels, key=LEVELS.index)


def foreign_bounds(seen, expected):
    """95% interval of a unit's share of foreign spikes: the exact Poisson interval of the refractory pairs seen, as a
    share of those expected, through seen / expected = 1 - (1 - foreign)^2; anything when none are expected."""
    if expected == 0:
        return 0.0, 1.0
    low = chi2.ppf(0.025, 2 * seen) / 2 if seen else 0.0
    high = chi2.ppf(0.975, 2 * seen + 2) / 2
    return tuple(1 - np.sqrt(1 - min(pairs / expected, 1)) for pairs in (low, high))


def label_caps(u):
    """(level, tag, reason) of each way a unit's label could be wrong that its refractory period does not rule out."""
    low, high = foreign_bounds(u['rp_seen'], u['rp_expected'])
    # Undefined when no refractory pairs are expected
    contamination = np.nan if u['rp_contamination'] is None else u['rp_contamination']
    foreign = f'foreign {100 * contamination:.0f}% (95% interval {100 * low:.0f}-{100 * high:.0f}%) from {u["rp_expected"]:.1f} pairs expected'
    drift = min(u['amp_thirds']) < 0.7 or max(u['amp_thirds']) > 1.4
    stability = f'presence {u["presence"]:.2f}, amplitude thirds {"/".join(f"{a:.2f}" for a in u["amp_thirds"])}'
    shape = sorted(set(u['failed']) & SHAPE_TESTS)
    caps = []
    if u['label'] == 'good':
        if high > 0.2:
            caps.append(('unsure', 'over foreign limit' if contamination > 0.2 else 'few pairs', f'good with {foreign}'))
        if u['presence'] < 0.5:
            caps.append(('unsure', 'presence', f'good with {stability}'))
        if drift:
            caps.append(('unsure', 'amplitude stability', f'good with {stability}'))
        if shape or u['proposed'] == 'noise':
            caps.append(('likely', 'shape test overruled', f'good though Bombcell proposed {u["proposed"]}, failing {", ".join(u["failed"]) or "nothing"}'))
        if not shape and u['proposed'] != 'noise' and (u['proposed'] != 'good' or u['failed']):
            caps.append(('likely', 'bombcell disagrees', f'good though Bombcell proposed {u["proposed"]}, failing {", ".join(u["failed"]) or "nothing"}'))
    if u['label'] == 'mua' and low <= 0.2:
        caps.append(('unsure', 'few pairs' if high > 0.2 else 'under foreign limit', f'mua with {foreign}'))
    if u['label'] == 'noise':
        caps.append(('likely' if u['proposed'] == 'noise' else 'unsure', 'waveform shape' if u['proposed'] == 'noise' else 'shape test overruled',
                     f'noise from its waveform; Bombcell proposed {u["proposed"]}, failing {", ".join(u["failed"]) or "nothing"}'))
    if u['label'] == 'unstable':
        caps.append(('likely' if u['presence'] < 0.5 else 'unsure', 'presence', f'unstable with {stability}'))
        caps.append(('likely' if drift else 'unsure', 'amplitude stability', f'unstable with {stability}'))
    return caps


def grouping_caps(pairs, merge):
    """(level, tag, reason) of each pair of an item whose merge or separation its correlogram centre does not decide:
    merged without timing evidence or with spikes at the centre; kept apart, with waveforms alike across channels (the
    app's footprint correlation for a possible merge, 0.85), with an empty or untested centre."""
    together = {u: k for k, merged in enumerate(merge) for u in merged}
    caps = []
    for p in pairs:
        merged = p['a'] in together and together[p['a']] == together.get(p['b'])
        alike = p['footprint'] is not None and p['footprint'] >= 0.85
        centre = f'{p["a"]}+{p["b"]}: centre/flank {p["notch"]:.2f} from {p["centre_expected"]:.1f} centre pairs expected'
        if merged and np.isnan(p['notch']):
            caps.append(('likely', 'timing untestable', f'merged {centre}'))
        if merged and 0.2 < p['notch'] <= 0.5:
            caps.append(('likely', 'partial notch', f'merged {centre}'))
        if merged and p['notch'] > 0.5:
            caps.append(('unsure', 'spikes at centre', f'merged {centre}'))
        if not merged and alike and np.isnan(p['notch']):
            caps.append(('likely', 'timing untestable', f'kept apart {centre}'))
        if not merged and alike and p['notch'] <= 0.5:
            caps.append(('unsure', 'empty centre', f'kept apart {centre}'))
    return caps


def merge_without_stake(parts, label):
    """Why a merge cannot change which units are good, else None: a small piece (all parts but the largest at most 10%
    of the spikes, under the 20% of foreign spikes a good unit may hold), or no part a good unit on its own (500 spikes
    and foreign spikes not surely over 20%) and the merged unit not good."""
    sizes = [p['n_spikes'] for p in parts]
    alone = [p['n_spikes'] >= 500 and foreign_bounds(p['rp_seen'], p['rp_expected'])[0] <= 0.2 for p in parts]
    if (sum(sizes) - max(sizes)) / sum(sizes) <= 0.1:
        return 'small piece'
    if not any(alone) and label != 'good':
        return 'no good at stake'
    return None


def keep_without_stake(labels):
    """Why keeping units apart cannot count one neuron twice among the good units, else None: fewer than two are good."""
    return 'no good at stake' if sum(label == 'good' for label in labels) < 2 else None
