"""Cross-correlogram of two units at a chosen resolution, with chance level, the centre test and both autocorrelograms:
ccg.py SORT A B REACH_MS BIN_MS OUT.png   (A, B: original clusters, '257' or '257+827'; positive lag = B after A).

Prints the counts per bin beside the count expected if the two fired independently at their mean rates, then the
centre test exactly as the evidence states it (pairs 0.25-1 ms apart against the 2-10 ms flank and the 10-50 ms rate).
"""
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from sortdata import RATE_HZ, centre_line, lags_within, rows_of, spike_table, units_of

sort, spec_a, spec_b, reach_ms, bin_ms, out = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), float(sys.argv[5]), sys.argv[6]
spike_times, spike_clusters = spike_table(sort)
a, b = spike_times[rows_of(spike_clusters, units_of(spec_a))], spike_times[rows_of(spike_clusters, units_of(spec_b))]
duration_s = spike_times.max() / RATE_HZ
step = int(round(bin_ms * RATE_HZ / 1000))
reach = int(reach_ms * RATE_HZ / 1000) // step * step
edges = np.arange(-reach, reach + 1, step)
lag_ms = edges[:-1] / RATE_HZ * 1000
lags = lags_within(a, b, max(reach, int(0.05 * RATE_HZ)))
cross = np.histogram(lags, bins=edges)[0]
chance = len(a) * len(b) / duration_s * step / RATE_HZ

print(f'{spec_a}: {len(a)} spikes, {spec_b}: {len(b)} spikes, {duration_s / 60:.1f} min; chance {chance:.1f} pairs per {step / RATE_HZ * 1000:.2f} ms bin')
print('bin_start_ms  pairs  x_chance')
for lag, count in zip(lag_ms, cross):
    print(f'{lag:12.2f}  {count:5d}  {count / chance:5.2f}')
print(centre_line(lags))
print(f'pairs within 0.25 ms (one spike on both templates): {int(np.sum(np.abs(lags) < 0.00025 * RATE_HZ))}')

fig, axes = plt.subplots(1, 3, figsize=(15, 3.6), facecolor='white')
axes[0].bar(lag_ms, cross, width=bin_ms, align='edge', color='gray', linewidth=0)
axes[0].axhline(chance, color='black', linewidth=0.8, linestyle='--')
axes[0].set_title(f'{spec_b} after {spec_a} at positive lags; dashed = chance')
for ax, train, spec in [(axes[1], a, spec_a), (axes[2], b, spec_b)]:
    own = lags_within(train, train, reach)
    ax.bar(lag_ms, np.histogram(own[own != 0], bins=edges)[0], width=bin_ms, align='edge', color='black', linewidth=0)
    ax.set_title(f'{spec} with itself')
for ax in axes:
    ax.set_xlabel('lag (ms)')
    ax.set_ylabel('pairs')
fig.tight_layout()
fig.savefig(out, dpi=100)
