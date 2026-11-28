"""Rate and amplitude of units over the session, for drift pieces and units that come and go:
timecourse.py SORT UNITS BLOCK_MIN OUT.png   (UNITS: space-separated in quotes, each '257' or '257+827').

Prints, per block of BLOCK_MIN minutes, each unit's spike count and median Kilosort amplitude. Pieces of one neuron
split by drift take turns: one fades as the next appears, and the amplitude trend runs on across the hand-off.
"""
import os
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from sortdata import RATE_HZ, rows_of, spike_table, units_of

sort, specs, block_min, out = sys.argv[1], sys.argv[2].split(), float(sys.argv[3]), sys.argv[4]
spike_times, spike_clusters = spike_table(sort)
amplitudes = np.load(os.path.join(sort, 'amplitudes.npy')).ravel()
edges = np.arange(0, spike_times.max() / RATE_HZ / 60 + block_min, block_min)
fig, axes = plt.subplots(2, 1, figsize=(12, 6), facecolor='white', sharex=True)
print('block_start_min  ' + '  '.join(f'{spec}: n / median amplitude' for spec in specs))
table = []
for spec in specs:
    rows = rows_of(spike_clusters, units_of(spec))
    minutes = spike_times[rows] / RATE_HZ / 60
    block = np.digitize(minutes, edges) - 1
    table.append([(int(np.sum(block == k)), float(np.median(amplitudes[rows][block == k])) if np.any(block == k) else float('nan')) for k in range(len(edges) - 1)])
    step = max(1, len(rows) // 6000)
    axes[0].plot(edges[:-1], [n for n, _ in table[-1]], drawstyle='steps-post', label=spec)
    axes[1].scatter(minutes[::step], amplitudes[rows][::step], s=1, linewidths=0, label=spec)
for k, start in enumerate(edges[:-1]):
    print(f'{start:15.0f}  ' + '  '.join(f'{n:6d} / {amplitude:6.1f}' for n, amplitude in (unit[k] for unit in table)))
axes[0].set_ylabel(f'spikes per {block_min:.0f} min')
axes[0].legend()
axes[1].set_ylabel('Kilosort amplitude')
axes[1].set_xlabel('time (min)')
fig.tight_layout()
fig.savefig(out, dpi=100)
