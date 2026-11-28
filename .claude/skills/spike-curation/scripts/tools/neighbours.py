"""The centre test of one unit with each of its neighbours, the control for a pair under question:
neighbours.py SORT A RADIUS_UM.

For every cluster whose template peaks within RADIUS_UM of A's: the centre pairs seen and expected exactly as in the
evidence, and its footprint correlation with A. Most neighbours are other cells; those with a footprint like A's
show what different cells with a similar waveform look like here. A pair of one neuron sits far below them.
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
