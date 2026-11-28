"""The centre test of one unit with each of its neighbours, the control for a pair under question:
neighbours.py SORT A RADIUS_UM.

For every cluster whose template peaks within RADIUS_UM of A's: the centre pairs seen and expected exactly as in the
evidence, and its footprint correlation with A. Most neighbours are other cells; those with a footprint like A's
(r >= 0.9) show how deep the sorter's own dip at overlapping spikes is here. A pair of one neuron sits far below them.
"""
import sys

import numpy as np

from sortdata import RATE_HZ, centre_test, footprints, lags_within, rows_of, spike_table, units_of

sort, spec, radius = sys.argv[1], sys.argv[2], float(sys.argv[3])
spike_times, spike_clusters = spike_table(sort)
amplitude, channel_xy = footprints(sort)
home = units_of(spec)
a = spike_times[rows_of(spike_clusters, home)]
peak = channel_xy[amplitude[home[0]].argmax()]
near = np.linalg.norm(channel_xy - peak, axis=1) <= 100
rows = []
for cluster in np.unique(spike_clusters):
    away = np.linalg.norm(channel_xy[amplitude[cluster].argmax()] - peak)
    if cluster not in home and away <= radius:
        b = spike_times[spike_clusters == cluster]
        seen, flank, wide, share = centre_test(lags_within(a, b, int(0.05 * RATE_HZ)))
        rows.append((max(flank, wide), cluster, len(b), away, seen, share, np.corrcoef(amplitude[home[0]][near], amplitude[cluster][near])[0, 1]))
print(f'neighbours of {spec} ({len(a)} spikes) within {radius:.0f} um, most expected centre pairs first')
print('cluster  spikes  um_away  footprint_r  centre_expected  centre_seen  seen/expected')
for expected, cluster, n, away, seen, share, footprint_r in sorted(rows, reverse=True):
    print(f'{cluster:7d}  {n:6d}  {away:7.0f}  {footprint_r:11.2f}  {expected:15.1f}  {seen:11d}  {share:13.2f}')
testable = [(share, footprint_r) for expected, _, _, _, _, share, footprint_r in rows if expected >= 10]
alike = [share for share, footprint_r in testable if footprint_r >= 0.9]
print(f'median seen/expected over the {len(testable)} neighbours with 10 or more expected: {np.median([s for s, _ in testable]) if testable else float("nan"):.2f}; '
      f'over the {len(alike)} with footprint r >= 0.9: {np.median(alike) if alike else float("nan"):.2f}')
