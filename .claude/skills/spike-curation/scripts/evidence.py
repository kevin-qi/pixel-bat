"""Merge and label evidence of the open items of one sort, as text and figures for the agent reviewers and as JSON for
the mechanical steps: evidence.py SORT CURATION FOLDER (SORT is served on port 8796; FOLDER is the pass folder)."""
import itertools
import json
import os
import sys
import urllib.parse
import urllib.request

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import poisson

from pixelbat.curation.labels import block_rates, handoff, notch_rates, pair_lags
from pixelbat.curation.state import duplicate_window, not_duplicate
from pixelbat.curation.waveforms import WINDOW

SERVER = 'http://localhost:8796'
UNITS_PER_SHEET = 8
COLOURS = ['black', 'tab:orange', 'tab:blue', 'tab:pink', 'tab:olive', 'tab:cyan', 'tab:brown', 'tab:purple']
SIZE_BINS_MS = [(1, 4), (4, 10), (10, 30)]
ABBREVIATION = {'num_positive_peaks': 'nPos', 'num_negative_peaks': 'nNeg', 'peak_to_trough_duration': 'ptd',
                'waveform_baseline_flatness': 'flat', 'peak_after_to_trough_ratio': 'pa/t', 'exp_decay': 'decay',
                'num_spikes': 'nspk', 'presence_ratio': 'pres', 'refractory_good': 'refr'}


def get(endpoint, query):
    """JSON answer of the curation server about the sort."""
    return json.load(urllib.request.urlopen(f'{SERVER}/{endpoint}?sort={urllib.parse.quote(sort, safe="")}&curation={curation}{query}', timeout=3600))


def lag_rate(lags, start_ms, end_ms, rate_hz):
    """Spike pairs per ms of lag with lags from start_ms to end_ms."""
    lo, hi = int(np.ceil(start_ms * rate_hz / 1000)), int(np.floor(end_ms * rate_hz / 1000))
    return np.count_nonzero((lags >= lo) & (lags <= hi)) / ((hi - lo + 1) / (rate_hz / 1000))


def since_last(a, b):
    """Samples from the last spike of b strictly before each spike of a (inf without one)."""
    before = np.searchsorted(b, a, side='left') - 1
    return np.where(before >= 0, a - b[before.clip(0)], np.inf)


def size_after(amp_a, since, quiet, rate_hz):
    """Median amplitude of a's spikes in each interval bin after an event, over its median when quiet; spikes per bin."""
    baseline = np.median(amp_a[quiet])
    sizes = []
    for start, end in SIZE_BINS_MS:
        inside = (since >= start * rate_hz / 1000) & (since < end * rate_hz / 1000)
        sizes.append((np.median(amp_a[inside]) / baseline if inside.any() else np.nan, int(inside.sum())))
    return sizes


def thirds(seconds, amplitudes, duration):
    """Median amplitude in each third of the session over the overall median."""
    third = np.minimum((seconds / duration * 3).astype(int), 2)
    overall = np.median(np.abs(amplitudes))
    return [np.median(np.abs(amplitudes[third == k])) / overall if (third == k).any() else np.nan for k in range(3)]


def fmt(value, digits):
    """A number for the text, '-' when missing."""
    return '-' if value is None or (isinstance(value, float) and np.isnan(value)) else f'{value:.{digits}f}'


def percent(share):
    """A share as a percentage for the text, '-' when missing."""
    return '-' if share is None else fmt(100 * share, 1)


sort, curation, out = sys.argv[1:4]
cache = f'{sort}/curation/cache'
os.makedirs(out, exist_ok=True)
table = get('table', '')
meta = get('session', '')
rate_hz, duration = meta['rate_hz'], meta['n_samples'] / meta['rate_hz']

# Spike trains and Kilosort amplitudes of the original units
spike_times = np.load(f'{sort}/spike_times.npy').ravel()
spike_clusters = np.load(f'{sort}/spike_clusters.npy').ravel()
ks_amplitudes = np.load(f'{sort}/amplitudes.npy').ravel()
order = np.argsort(spike_clusters, kind='stable')
ids = np.array(meta['ids'])
bounds = np.searchsorted(spike_clusters[order], ids)
samples = dict(zip(ids.tolist(), np.split(spike_times[order].astype(np.int64), bounds[1:])))
amplitudes = dict(zip(ids.tolist(), np.split(ks_amplitudes[order], bounds[1:])))
amplitude_sample = np.load(f'{cache}/amplitude_sample.npy')
templates = np.load(f'{cache}/templates.npy', mmap_mode='r')
channel_xy = np.load(f'{cache}/channel_positions.npy')
shape = pd.read_csv(f'{cache}/shape_draw0.csv', index_col=0)
counts = pd.read_csv(f'{cache}/units.csv', index_col='cluster_id')['num_spikes']
row_of = {u: i for i, u in enumerate(meta['ids'])}
window = duplicate_window(sort)

# Current units: spikes (duplicates dropped as the tool does) and amplitude stability
units = {u['unit']: u for u in table['units']}
trains = {}
for unit, record in units.items():
    together = np.concatenate([samples[m] for m in record['members']])
    spike_order = np.argsort(together, kind='stable')
    kept = not_duplicate(together[spike_order], window) if len(record['members']) > 1 else np.ones(len(together), bool)
    trains[unit] = (together[spike_order][kept], np.concatenate([amplitudes[m] for m in record['members']])[spike_order][kept])
    sample = np.concatenate([amplitude_sample[row_of[m]] for m in record['members']])
    sample = sample[~np.isnan(sample[:, 0])]
    record['amp_thirds'] = thirds(sample[:, 0], sample[:, 1], duration)
    record['blocks'] = block_rates(trains[unit][0], meta['n_samples'], rate_hz)
    # Waveform of the largest member: peak-to-peak on its largest channel, polarity there, spatial decay
    largest = max(record['members'], key=counts.get)
    waveform = templates[row_of[largest]][WINDOW]
    peak = np.ptp(waveform, axis=0).argmax()
    record['peak_xy'], record['footprint'] = channel_xy[peak], np.ptp(waveform, axis=0)
    record['p2p'] = float(np.ptp(waveform[:, peak]))
    record['positive'] = bool(waveform[:, peak].max() > -waveform[:, peak].min())
    record['exp_decay'], record['spread'] = shape.loc[largest, 'exp_decay'], shape.loc[largest, 'spread']


# Every pair of current units with peak channels within 60 um: correlogram centre over flank and the pairs expected in
# the centre. A unit's median over its testable neighbours is its local baseline: most neighbours are other cells, so
# this is what two different cells look like here (the sorter misses part of overlapping spikes).
unit_ids = list(units)
peak_xy = np.array([units[u]['peak_xy'] for u in unit_ids])
tests = {}
for i, j in np.argwhere(np.triu(np.linalg.norm(peak_xy[:, None] - peak_xy[None], axis=2) <= 60, 1)):
    a, b = unit_ids[i], unit_ids[j]
    centre, flank = notch_rates(trains[a][0], trains[b][0], rate_hz)
    near = np.linalg.norm(channel_xy - units[max((a, b), key=lambda u: units[u]['n_spikes'])]['peak_xy'], axis=1) <= 100
    tests[(a, b)] = (centre / flank if flank > 0 else np.nan, flank * 1.5, float(np.corrcoef(units[a]['footprint'][near], units[b]['footprint'][near])[0, 1]))
# Baselines of a unit: over all its testable neighbours, and over those with a footprint like its own (r >= 0.9), for
# which the sorter's dip at overlapping spikes is deepest
baseline, alike = {}, {}
for unit in unit_ids:
    mine = [(ratio, footprint_r) for pair, (ratio, expected, footprint_r) in tests.items() if unit in pair and expected >= 10]
    baseline[unit] = (float(np.median([r for r, _ in mine])) if mine else np.nan, len(mine))
    similar = [r for r, footprint_r in mine if footprint_r >= 0.9]
    alike[unit] = (float(np.median(similar)) if similar else np.nan, len(similar))
testable = sum(expected >= 10 for _, expected, _ in tests.values())
empty = sum(expected >= 10 and ratio <= 0.15 for ratio, expected, _ in tests.values())


def time_course(rates):
    """Spikes per 5-minute block as digits 0-9 of the unit's busiest block."""
    return ''.join(str(int(round(9 * r / rates.max()))) for r in rates)


def turn_taking(rates):
    """Group turn-taking from block rates: (1 - mean pairwise overlap of the time courses) x steadiness of the summed
    rate (1 - its CV / the largest unit CV), as the tool's pair hand-off; with the overlap and the CVs."""
    shares = [r / r.sum() for r in rates]
    overlap = np.mean([np.minimum(a, b).sum() for a, b in itertools.combinations(shares, 2)])
    cv = [np.std(r) / np.mean(r) for r in rates]
    total = np.sum(rates, axis=0)
    cv_sum = np.std(total) / np.mean(total)
    return (1 - overlap) * (1 - cv_sum / max(cv)), overlap, cv_sum, max(cv)


def refractory_test(u):
    """Whether a unit's refractory pairs are compatible with the 20% foreign limit: P(this many pairs or more | exactly
    20% foreign), or 'untested' under 5 pairs expected at that limit (seen/expected = 1 - (1 - foreign)^2 = 0.36)."""
    expected = u['rp_expected'] or 0
    return f'P={poisson.sf(u["rp_seen"] - 1, 0.36 * expected):.3f}' if 0.36 * expected >= 5 else 'untested'


def unit_line(unit):
    """One unit's evidence in one line."""
    u = units[unit]
    failed = ','.join(ABBREVIATION.get(test, test) for test in u['failed'])
    return (f'{unit} n={u["n_spikes"]} {u["rate"]:.2f}Hz foreign={percent(u["rp_contamination"])}%'
            f'({u["rp_seen"]}/{fmt(u["rp_expected"], 1)}) ksR={fmt(u["ks_ratio"], 2)} isi={fmt(None if u["short_fraction"] is None else 100 * u["short_fraction"], 2)}%'
            f' amp={fmt(u["amplitude"], 0)}uV snr={fmt(u["snr"], 1)} pres={fmt(u["presence"], 2)}'
            f' ampT={"/".join(fmt(v, 2) for v in u["amp_thirds"])} p2p={u["p2p"]:.0f}uV {"positive" if u["positive"] else "negative"}'
            f' width={fmt(u["duration_ms"], 2)}ms decay={fmt(u["exp_decay"], 3)}/um spread={fmt(u["spread"], 0)}um depth={u["depth"]:.0f}um prop={u["proposed"]}'
            + f' refr_test={refractory_test(u)}'
            + (f' fail={failed}' if failed else '') + (' nonsomatic' if u.get('non_somatic') else '')
            + (f' draws=[{u["draws"]}]' if u['flips'] else '')
            + (f' merged_from={"+".join(map(str, u["members"]))}' if len(u['members']) > 1 else ''))


def pair_evidence(a, b, listed):
    """Timing, size and merged-unit evidence of two current units."""
    (ta, amp_a), (tb, amp_b) = trains[a], trains[b]
    lags = pair_lags(ta, tb, int(0.05 * rate_hz))
    centre, flank = notch_rates(ta, tb, rate_hz)
    # Centre pairs seen (0.25-1 ms either side) and the number expected there from the 10-50 ms rate of the pair, which
    # counts only the periods in which both fire and lies outside either unit's own recovery
    seen = int(np.count_nonzero((np.abs(lags) >= 0.00025 * rate_hz) & (np.abs(lags) <= 0.001 * rate_hz)))
    wide = np.count_nonzero(np.abs(lags) >= 0.01 * rate_hz) / 80 * 1.5
    sides = {}
    for side, sign in [('b_after_a', 1), ('a_after_b', -1)]:
        signed = sign * lags
        sides[side] = {'centre': lag_rate(signed, 0.25, 1, rate_hz), 'near': lag_rate(signed, 2, 10, rate_hz),
                       'far': lag_rate(signed, 10, 20, rate_hz)}
    duplicate = np.count_nonzero(np.abs(lags) <= int(0.00025 * rate_hz))
    # Firing of one unit in the 10 ms after the other, as a multiple of chance
    chance = len(ta) * len(tb) / (duration * rate_hz) * 0.00975 * rate_hz
    burst = {'b_after_a': np.count_nonzero((lags > 0.00025 * rate_hz) & (lags <= 0.01 * rate_hz)) / chance,
             'a_after_b': np.count_nonzero((-lags > 0.00025 * rate_hz) & (-lags <= 0.01 * rate_hz)) / chance}
    # Spike size after the other unit's spike and after the unit's own
    size = {}
    for name, (t_self, amp_self, t_other) in {'a': (ta, amp_a, tb), 'b': (tb, amp_b, ta)}.items():
        own, other = since_last(t_self, t_self), since_last(t_self, t_other)
        quiet = (own > 0.1 * rate_hz) & (other > 0.1 * rate_hz)
        # After the other unit's spike, only spikes whose own previous spike is over 30 ms back, so that the unit's own
        # recovery is not read as the other's
        rested = own > 0.03 * rate_hz
        size[name] = {'after_other': size_after(amp_self[rested], other[rested], quiet[rested], rate_hz), 'after_own': size_after(amp_self, own, quiet, rate_hz)}
    merged = get('merged', f'&units={a},{b}')
    step = int(0.0005 * rate_hz)
    fine = np.histogram(lags, bins=np.arange(-10 * step, 10 * step + 1, step))[0].tolist()
    return {'a': a, 'b': b, 'centre_seen': seen, 'centre_wide': wide, 'fine': fine, 'fine_chance': len(ta) * len(tb) / (duration * rate_hz) * step, 'footprint': listed['footprint'], 'handoff': listed['handoff'], 'ks_verdict': listed['verdict'],
            'ks_ratio': listed['ratio'], 'notch': centre / flank if flank * 1.5 >= 5 else np.nan, 'centre_expected': flank * 1.5,
            'sides': sides, 'duplicate_ratio': duplicate / (2 * int(0.00025 * rate_hz) + 1) * (rate_hz / 1000) / flank if flank > 0 else np.nan,
            'duplicates': int(duplicate), 'burst': burst, 'size': size,
            'merged_foreign': merged['rp_contamination'], 'merged_seen': merged['rp_seen'], 'merged_expected': merged['rp_expected']}


def side_notch(p, side, flank):
    """Centre over one flank on one side of a pair's correlogram; undefined under 3 centre pairs expected."""
    return p['sides'][side]['centre'] / p['sides'][side][flank] if p['sides'][side][flank] * 0.75 >= 3 else np.nan


def dip(a, b):
    """Centre over flank that unrelated cells show beside these units: the look-alike baseline of either when there is
    one, else the baseline over all neighbours, else 1 (no dip)."""
    known = [value for value, _ in (alike[a], alike[b], baseline[a], baseline[b]) if not np.isnan(value)]
    return min(known[0], 1) if known else 1


def pair_line(p):
    """One pair's evidence in two lines."""
    size = lambda who, kind: '/'.join(f'{fmt(v, 2)}({n})' for v, n in p['size'][who][kind])
    return (f'  pair {p["a"]}+{p["b"]}: fp_r={fmt(p["footprint"], 3)} notch={fmt(p["notch"], 2)} (centre pairs expected {p["centre_expected"]:.0f})'
            f' side_notch b>a={fmt(side_notch(p, "b_after_a", "near"), 2)}|{fmt(side_notch(p, "b_after_a", "far"), 2)}'
            f' a>b={fmt(side_notch(p, "a_after_b", "near"), 2)}|{fmt(side_notch(p, "a_after_b", "far"), 2)}'
            f' dup={p["duplicates"]}(x{fmt(p["duplicate_ratio"], 1)}) burst b>a={fmt(p["burst"]["b_after_a"], 1)}x a>b={fmt(p["burst"]["a_after_b"], 1)}x'
            f' handoff={fmt(p["handoff"], 2)} ksR={fmt(p["ks_ratio"], 2)}({p["ks_verdict"]})'
            f' merged_foreign={percent(p["merged_foreign"])}%({p["merged_seen"]}/{fmt(p["merged_expected"], 1)})'
            f'\n    fine ccg, pairs per 0.5 ms bin from -5 to +5 ms ({p["b"]} after {p["a"]} at the right; chance {p["fine_chance"]:.1f} per bin): {" ".join(map(str, p["fine"]))}'
            f'\n    centre pairs (0.25-1 ms either side): seen {p["centre_seen"]}; expected {p["centre_expected"]:.1f} from the 2-10 ms flank, {p["centre_wide"]:.1f} from the 10-50 ms rate of the pair;'
            f' P(this few or fewer | unrelated cells with the local dip)={poisson.cdf(p["centre_seen"], p["centre_wide"] * dip(p["a"], p["b"])):.3f}'
            f'\n    local baseline (median centre/flank with testable neighbours, mostly other cells): {p["a"]} all {fmt(baseline[p["a"]][0], 2)} over {baseline[p["a"]][1]}, look-alike (footprint r >= 0.9) {fmt(alike[p["a"]][0], 2)} over {alike[p["a"]][1]};'
            f' {p["b"]} all {fmt(baseline[p["b"]][0], 2)} over {baseline[p["b"]][1]}, look-alike {fmt(alike[p["b"]][0], 2)} over {alike[p["b"]][1]}'
            f'\n    size {p["a"]} after {p["b"]}={size("a", "after_other")} after own={size("a", "after_own")};'
            f' {p["b"]} after {p["a"]}={size("b", "after_other")} after own={size("b", "after_own")}')


# Open items: merge groups with an unlabelled unit and possible pairs with both unlabelled, neither kept apart
labelled = {u for u, r in units.items() if r['label'] is not None and not r['auto_few']}
open_items = [g for g in table['groups'] if not g['kept'] and len(g['units']) > 1
              and (any(u not in labelled for u in g['units']) if g['section'] == 'groups' else not set(g['units']) & labelled)]
items = []
for k, group in enumerate(open_items):
    key_of = {u: min(units[u]['members']) for u in group['units']}
    listed = {frozenset(map(int, key.split('|'))): p for key, p in group['pairs'].items()}
    if len(group['units']) <= 5:
        chosen = list(itertools.combinations(group['units'], 2))
    else:
        # Large groups: each unit with its two most similar partners by footprint (none when undefined)
        ranked = {u: sorted([v for v in group['units'] if v != u], key=lambda v: -(listed[frozenset((key_of[u], key_of[v]))]['footprint'] or -1)) for u in group['units']}
        # and every unit with the largest, which the fragment rule reads
        largest = max(group['units'], key=lambda u: units[u]['n_spikes'])
        chosen = list(dict.fromkeys([tuple(sorted((u, v))) for u in group['units'] for v in ranked[u][:2]] + [tuple(sorted((u, largest))) for u in group['units'] if u != largest]))
    pairs = [pair_evidence(a, b, listed[frozenset((key_of[a], key_of[b]))]) for a, b in chosen]
    items.append({'item': f'g{k}', 'all_pairs': group['pairs'], 'section': group['section'], 'units': group['units'], 'proposer': group['proposer'],
                  'kilosort': group['kilosort'], 'also_similar': group['also_similar'], 'if_merged': group['if_merged'], 'pairs': pairs})

# Pairs nobody proposed whose correlogram centre is nearly empty with enough pairs expected: each unit in its emptiest
# pair, units of open items and noise left out, and pairs already decided (together in a listed group, or by an earlier pass)
decided = json.load(open(f'{os.path.dirname(out)}/decided_pairs.json'))
busy = {u for item in items for u in item['units']}
noise = {u for u, r in units.items() if (r['label'] or r['proposed']) == 'noise'}
together = {frozenset((a, b)) for g in table['groups'] for a in g['units'] for b in g['units']}
key_of_pair = lambda a, b: sorted([sorted(units[a]['members']), sorted(units[b]['members'])])
found = sorted((ratio, a, b) for (a, b), (ratio, expected, _) in tests.items() if expected >= 10 and ratio <= 0.15 and not {a, b} & (busy | noise)
               and frozenset((a, b)) not in together and key_of_pair(a, b) not in decided)
taken = set()
for ratio, a, b in found:
    if not {a, b} & taken:
        taken |= {a, b}
        footprint_r = tests[(a, b)][2]
        merged = get('merged', f'&units={a},{b}')
        listed = {'footprint': footprint_r, 'handoff': float(handoff(units[a]['blocks'], units[b]['blocks'])), 'verdict': 'not tested', 'ratio': None}
        items.append({'item': f'x{len(taken) // 2 - 1}', 'all_pairs': {'only': listed}, 'section': 'extra', 'units': [a, b], 'proposer': None, 'kilosort': 'not proposed',
                      'also_similar': [], 'if_merged': {k: merged[k] for k in ['n_spikes', 'rp_contamination', 'rp_seen', 'rp_expected', 'ks_ratio', 'duplicates', 'bombcell']},
                      'pairs': [pair_evidence(a, b, listed)]})
grouped = {u for item in items for u in item['units']}
single = sorted(u for u in units if u not in grouped and units[u]['label'] is None)
for item in items:
    item['members'] = {u: units[u]['members'] for u in item['units']}

def chain_lines(item):
    """Time course of every unit of a group and the group's turn-taking, footprint and depth range."""
    score, overlap, cv_sum, cv_max = turn_taking([units[u]['blocks'] for u in item['units']])
    footprints = [p['footprint'] for p in item['all_pairs'].values() if p['footprint'] is not None]
    depths = [units[u]['depth'] for u in item['units']]
    return (f'  time course (spikes per 5-min block, 0-9 of each unit\'s busiest block):\n'
            + ''.join(f'    {u}: {time_course(units[u]["blocks"])}\n' for u in item['units'])
            + f'  turn-taking={score:.2f} (mean overlap of time courses {overlap:.2f}; summed-rate CV {cv_sum:.2f} vs largest unit CV {cv_max:.2f})'
            f' fp_r over all pairs min={fmt(min(footprints) if footprints else None, 3)} median={fmt(float(np.median(footprints)) if footprints else None, 3)}'
            f' depth {min(depths):.0f}-{max(depths):.0f}um\n')


# Text batches of at most GROUPS_PER_BATCH groups and BATCH_CHARACTERS characters
blocks = []
for item in items:
    m = item['if_merged']
    who = f'proposed by {item["proposer"]}, {item["kilosort"]}' if item['proposer'] else 'similar waveforms' if item['section'] == 'groups' else f'not proposed by anyone: one of {empty} pairs with an empty correlogram centre among {testable} testable neighbouring pairs searched' if item['section'] == 'extra' else 'possible merge found by the tool'
    blocks.append(f'{item["item"]} [{who}] units {"+".join(map(str, item["units"]))}'
                  + (f' (also similar: {",".join(map(str, item["also_similar"]))})' if item['also_similar'] else '')
                  + f'\n  all merged: n={m["n_spikes"]} foreign={percent(m["rp_contamination"])}%({m["rp_seen"]}/{fmt(m["rp_expected"], 1)})'
                  f' ksR={fmt(m["ks_ratio"], 2)} dup_dropped={m["duplicates"]} bombcell={m["bombcell"]}\n'
                  + ''.join(f'  unit {unit_line(unit)}\n' for unit in item['units'])
                  + chain_lines(item)
                  + ''.join(pair_line(p) + '\n' for p in item['pairs']))
for item, block in zip(items, blocks):
    item['text'] = block
## Figures
reach = int(0.025 * rate_hz)
edges = np.arange(-reach, reach + 1, int(0.0005 * rate_hz))
lag_ms = edges[:-1] / rate_hz * 1000
time_ms = np.arange(WINDOW.stop - WINDOW.start) / rate_hz * 1000


def waveform_of(unit):
    """Mean waveform of a unit's largest member, time by channel."""
    return templates[row_of[max(units[unit]['members'], key=counts.get)]][WINDOW]


def draw_waveforms(ax, shown, n_sites):
    """Mean waveforms of units at the sites nearest the first unit's peak, each trace at its site's position."""
    waveforms = [waveform_of(unit) for unit in shown]
    peak = np.ptp(waveforms[0], axis=0).argmax()
    near = np.argsort(np.linalg.norm(channel_xy - channel_xy[peak], axis=1))[:n_sites]
    largest = max(np.ptp(w[:, near], axis=0).max() for w in waveforms)
    for waveform, colour in zip(waveforms, COLOURS):
        for site in near:
            ax.plot(channel_xy[site, 0] + time_ms * 8, channel_xy[site, 1] + waveform[:, site] / largest * 25, color=colour, linewidth=0.9)
    ax.set_xlabel(f'site x (um); each trace 3 ms; largest peak-to-peak {largest:.0f} uV')
    ax.set_ylabel('site depth (um)')


def draw_lags(ax, lags, colour, fill):
    """Correlogram of lags, 0.5 ms bins to 25 ms either side."""
    histogram = np.histogram(lags, bins=edges)[0]
    if fill:
        ax.bar(lag_ms, histogram, width=0.5, align='edge', color=colour, linewidth=0)
    else:
        ax.step(lag_ms, histogram / max(histogram.max(), 1), where='post', color=colour, linewidth=0.8)


def draw_amplitudes(ax, shown):
    """Kilosort amplitude of at most 4000 spikes per unit over the session."""
    for unit, colour in zip(shown, COLOURS):
        samples_of, amplitudes_of = trains[unit]
        step = max(1, len(samples_of) // 4000)
        ax.scatter(samples_of[::step] / rate_hz / 60, amplitudes_of[::step], s=1, color=colour, linewidths=0)
    ax.set_xlim(0, duration / 60)
    ax.set_xlabel('time (min)')
    ax.set_ylabel('Kilosort amplitude')


# Groups and pairs: waveforms, amplitudes over time, then one correlogram per listed pair
for item in items:
    shown = item['units'][:len(COLOURS)]
    pairs = [p for p in item['pairs'] if p['a'] in shown and p['b'] in shown][:12]
    # What the figure leaves out is said in the item's text
    if len(pairs) < len(item['pairs']) or len(shown) < len(item['units']):
        item['text'] += (f'  FIGURE: draws units {", ".join(map(str, shown))} and the correlograms of {", ".join(f"{p["a"]}+{p["b"]}" for p in pairs)}; '
                         f'the other units and pairs of this item are not drawn, and only the pairs listed above were computed '
                         f'({len(item["pairs"])} of {len(item["units"]) * (len(item["units"]) - 1) // 2}).\n')
    rows = 1 + int(np.ceil(len(pairs) / 4))
    fig = plt.figure(figsize=(14, 4.5 + 2.4 * (rows - 1)), facecolor='white')
    grid = fig.add_gridspec(rows, 4, height_ratios=[4.5] + [2.4] * (rows - 1))
    ax = fig.add_subplot(grid[0, :2])
    draw_waveforms(ax, shown, 12)
    ax.set_title(item['item'] + ': ' + ', '.join(f'{unit} {colour.removeprefix("tab:")}' for unit, colour in zip(shown, COLOURS)), fontsize=9)
    draw_amplitudes(fig.add_subplot(grid[0, 2:]), shown)
    for k, p in enumerate(pairs):
        ax = fig.add_subplot(grid[1 + k // 4, k % 4])
        draw_lags(ax, pair_lags(trains[p['a']][0], trains[p['b']][0], reach), 'gray', True)
        ax.set_title(f'{p["b"]} after {p["a"]} at positive lags (counts)', fontsize=8)
        ax.set_xlabel('lag (ms)')
        # Each unit's own correlogram, as a share of its largest bin
        own = ax.twinx()
        for unit in (p['a'], p['b']):
            lags = pair_lags(trains[unit][0], trains[unit][0], reach)
            draw_lags(own, lags[lags != 0], COLOURS[shown.index(unit)], False)
        own.set_yticks([])
    fig.tight_layout()
    item['figure'] = f'{item["item"]}.png'
    fig.savefig(f'{out}/{item["figure"]}', dpi=100)
    plt.close(fig)

# Single units: sheets of waveform, own correlogram and amplitudes over time
sheets = []
for k, start in enumerate(range(0, len(single), UNITS_PER_SHEET)):
    shown = single[start:start + UNITS_PER_SHEET]
    fig, axes = plt.subplots(len(shown), 3, figsize=(12, 1.6 * len(shown) + 0.6), facecolor='white', squeeze=False, width_ratios=[1, 1.2, 2])
    for row_axes, unit in zip(axes, shown):
        draw_waveforms(row_axes[0], [unit], 6)
        row_axes[0].set_xlabel('')
        row_axes[0].set_ylabel(f'unit {unit}', fontsize=10, fontweight='bold')
        lags = pair_lags(trains[unit][0], trains[unit][0], reach)
        draw_lags(row_axes[1], lags[lags != 0], 'black', True)
        draw_amplitudes(row_axes[2], [unit])
        row_axes[2].set_xlabel('')
    axes[-1, 1].set_xlabel('own correlogram: lag (ms), counts')
    axes[-1, 2].set_xlabel('time (min); Kilosort amplitude')
    fig.tight_layout()
    sheets.append({'figure': f'units_s{k}.png', 'units': shown})
    fig.savefig(f'{out}/units_s{k}.png', dpi=100)
    plt.close(fig)

for item in items:
    for p in item['pairs']:
        p['side_notch'] = {side: {flank: side_notch(p, side, flank) for flank in ['near', 'far']} for side in p['sides']}
# For the scan of a finished curation: good neighbours whose correlogram says one neuron, and good units over the limit
good = {u for u, r in units.items() if r['label'] == 'good'}
double_counts = [{'a': a, 'b': b, 'centre_over_flank': ratio, 'centre_expected': expected, 'footprint_r': footprint_r}
                 for (a, b), (ratio, expected, footprint_r) in tests.items() if {a, b} <= good and expected >= 10 and ratio <= 0.15]
over_limit = [{'unit': u, 'foreign': units[u]['rp_contamination'], 'pairs_expected': units[u]['rp_expected']} for u in sorted(good)
              if (units[u]['rp_expected'] or 0) >= 10 and units[u]['rp_contamination'] > 0.2]
json.dump({'double_counts': double_counts, 'over_limit': over_limit, 'unlabelled': sorted(u for u, r in units.items() if r['label'] is None), 'items': items, 'sheets': sheets, 'lines': {u: unit_line(u) for u in single}, 'units': {u: {k: units[u][k] for k in ['rp_seen', 'rp_expected', 'auto_few', 'n_spikes', 'rp_contamination', 'presence', 'proposed', 'flips', 'amp_thirds', 'members', 'label', 'failed', 'positive', 'p2p', 'snr']}
                                     for u in units}, 'single': single},
          open(f'{out}/evidence.json', 'w'), default=lambda v: None if np.isnan(v) else float(v))
print(f'{out}: {len(items)} open groups/pairs ({sum(len(i["pairs"]) for i in items)} pairs), '
      f'{len(single)} other unlabelled units, {len(units)} units')
