"""Cross-correlogram of two units at a chosen resolution, with chance level and both autocorrelograms:
ccg.py SORT A B REACH_MS BIN_MS OUT.png   (A, B: original clusters, '257' or '257+827'; positive lag = B after A).

Prints the counts per bin beside the count expected if the two fired independently at their mean rates, and the
centre (within 1.25 ms) as a share of the flanks (2 to REACH ms) on each side.
"""
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from sortdata import RATE_HZ, lags_within, rows_of, spike_table, units_of

sort, spec_a, spec_b, reach_ms, bin_ms, out = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), float(sys.argv[5]), sys.argv[6]
spike_times, spike_clusters = spike_table(sort)
a, b = spike_times[rows_of(spike_clusters, units_of(spec_a))], spike_times[rows_of(spike_clusters, units_of(spec_b))]
duration_s = spike_times.max() / RATE_HZ
step = int(round(bin_ms * RATE_HZ / 1000))
reach = int(reach_ms * RATE_HZ / 1000) // step * step
edges = np.arange(-reach, reach + 1, step)
lag_ms = edges[:-1] / RATE_HZ * 1000
cross = np.histogram(lags_within(a, b, reach), bins=edges)[0]
chance = len(a) * len(b) / duration_s * step / RATE_HZ

print(f'{spec_a}: {len(a)} spikes, {spec_b}: {len(b)} spikes, {duration_s / 60:.1f} min; chance {chance:.1f} pairs per {step / RATE_HZ * 1000:.2f} ms bin')
print('lag_ms  pairs  x_chance')
for lag, count in zip(lag_ms, cross):
    print(f'{lag:6.2f}  {count:5d}  {count / chance:5.2f}')
centre = (lag_ms >= -1.25) & (lag_ms < 1.25)
for side, flank in [('before A', lag_ms < -2), ('after A', lag_ms >= 2)]:
    print(f'centre (within 1.25 ms) per bin {cross[centre].mean():.1f}; flank {side} {cross[flank].mean():.1f}: centre/flank {cross[centre].mean() / cross[flank].mean():.2f}')
print(f'pairs expected within 1.25 ms from the busier flank: {max(cross[lag_ms < -2].mean(), cross[lag_ms >= 2].mean()) * centre.sum():.0f}, seen {cross[centre].sum()}')

fig, axes = plt.subplots(1, 3, figsize=(15, 3.6), facecolor='white')
axes[0].bar(lag_ms, cross, width=bin_ms, align='edge', color='gray', linewidth=0)
axes[0].axhline(chance, color='black', linewidth=0.8, linestyle='--')
axes[0].set_title(f'{spec_b} after {spec_a} at positive lags; dashed = chance')
for ax, train, spec in [(axes[1], a, spec_a), (axes[2], b, spec_b)]:
    ax.bar(lag_ms, np.histogram(lags_within(train, train, reach), bins=edges)[0], width=bin_ms, align='edge', color='black', linewidth=0)
    ax.set_title(f'{spec} with itself')
for ax in axes:
    ax.set_xlabel('lag (ms)')
    ax.set_ylabel('pairs')
fig.tight_layout()
fig.savefig(out, dpi=100)
