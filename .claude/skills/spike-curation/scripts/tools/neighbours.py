"""The sorter's own dip at overlapping spikes, measured on a unit's neighbours: neighbours.py SORT A RADIUS_UM.

For every cluster whose peak channel is within RADIUS_UM of A's, the cross-correlogram centre (within 1.25 ms) as a
share of its flanks (2 to 5 ms), with the pairs expected in the centre. Most neighbours are other cells, so the
bulk of these ratios is what two different cells look like in this recording; a pair far below it is unusual.
"""
import os
import sys

import numpy as np

from sortdata import RATE_HZ, lags_within, peak_channel, rows_of, spike_table, units_of

sort, spec, radius = sys.argv[1], sys.argv[2], float(sys.argv[3])
spike_times, spike_clusters = spike_table(sort)
channel_xy = np.load(os.path.join(sort, 'channel_positions.npy'))
home = units_of(spec)
a = spike_times[rows_of(spike_clusters, home)]
here = channel_xy[peak_channel(sort, home[0])]
reach = int(0.005 * RATE_HZ)
print(f'neighbours of {spec} ({len(a)} spikes) within {radius:.0f} um')
print('cluster  spikes  um_away  centre_expected  centre_seen  centre/flank')
rows = []
for cluster in np.unique(spike_clusters):
    away = np.linalg.norm(channel_xy[peak_channel(sort, cluster)] - here)
    if cluster not in home and away <= radius:
        b = spike_times[spike_clusters == cluster]
        lags = np.abs(lags_within(a, b, reach)) / RATE_HZ * 1000
        flank_per_ms = np.sum(lags >= 2) / 6
        rows.append((cluster, len(b), away, flank_per_ms * 2.5, int(np.sum(lags < 1.25))))
for cluster, n, away, expected, seen in sorted(rows, key=lambda row: -row[3]):
    print(f'{cluster:7d}  {n:6d}  {away:7.0f}  {expected:15.1f}  {seen:11d}  {seen / expected if expected else float("nan"):12.2f}')
