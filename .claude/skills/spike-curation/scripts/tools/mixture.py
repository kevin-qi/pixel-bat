"""Whether one unit holds two neurons: mixture.py SORT A OUT.png   (A: an original cluster, or '257+827' for a merged unit).

Cuts the unit's spikes in two in Kilosort's feature space (two Gaussians on the principal-component features of its
largest channels) and tests the two halves against each other. Two neurons give halves that each have a clean
refractory gap of their own while spikes of one half fall freely within 1.25 ms of the other; one neuron gives a cut
that is arbitrary (a gap between the halves as deep as within them) or that follows amplitude within bursts.
Prints the halves' sizes, each half's own centre/flank ratio, the ratio between the halves, and their amplitudes.
"""
import os
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from sklearn.mixture import GaussianMixture

from sortdata import RATE_HZ, lags_within, rows_of, spike_table, units_of

sort, spec, out = sys.argv[1], sys.argv[2], sys.argv[3]
spike_times, spike_clusters = spike_table(sort)
rows = rows_of(spike_clusters, units_of(spec))
amplitudes = np.load(os.path.join(sort, 'amplitudes.npy')).ravel()[rows]
# Features of every spike on its template's channels: the first component on the 4 nearest, the next two on the nearest
features = np.load(os.path.join(sort, 'pc_features.npy'), mmap_mode='r')
picked = np.sort(np.random.default_rng([0, units_of(spec)[0]]).choice(len(rows), min(len(rows), 20000), replace=False))
block = np.asarray(features[rows[picked]])
points = np.concatenate([block[:, 0, :4], block[:, 1:3, 0]], axis=1)
half = GaussianMixture(2, random_state=0).fit(points).predict(points)
times = spike_times[rows[picked]]
reach = int(0.005 * RATE_HZ)


def centre_over_flank(a, b):
    """Pairs within 1.25 ms as a share of what the 2 to 5 ms flanks predict there, and the pairs predicted."""
    lags = np.abs(lags_within(a, b, reach)) / RATE_HZ * 1000
    expected = np.sum(lags >= 2) / 6 * 2.5
    return (np.sum(lags < 1.25) / expected if expected else float('nan')), expected


print(f'{spec}: {len(rows)} spikes, {len(picked)} used')
for k in (0, 1):
    own = times[half == k]
    ratio, expected = centre_over_flank(own, own)
    print(f'half {k}: {np.sum(half == k)} spikes ({np.mean(half == k):.0%}), median amplitude {np.median(amplitudes[picked][half == k]):.1f}, '
          f'own centre/flank {ratio:.2f} ({expected:.0f} pairs expected)')
ratio, expected = centre_over_flank(times[half == 0], times[half == 1])
print(f'between the halves: centre/flank {ratio:.2f} ({expected:.0f} pairs expected)')
# Separation of the halves along the line joining their means, in pooled standard deviations
axis = points[half == 1].mean(axis=0) - points[half == 0].mean(axis=0)
along = points @ axis / np.linalg.norm(axis)
pooled = np.sqrt((along[half == 0].var() + along[half == 1].var()) / 2)
print(f'separation of the halves in feature space: {abs(along[half == 1].mean() - along[half == 0].mean()) / pooled:.1f} pooled s.d.')

fig, axes = plt.subplots(1, 3, figsize=(15, 4), facecolor='white')
for k, colour in [(0, 'tab:blue'), (1, 'tab:orange')]:
    axes[0].hist(along[half == k], bins=80, color=colour, alpha=0.6)
    axes[1].scatter(times[half == k] / RATE_HZ / 60, amplitudes[picked][half == k], s=1, linewidths=0, color=colour)
axes[0].set_xlabel('feature space, along the line joining the halves')
axes[1].set_xlabel('time (min)')
axes[1].set_ylabel('Kilosort amplitude')
edges = np.arange(-reach, reach + 1, int(0.00025 * RATE_HZ))
axes[2].bar(edges[:-1] / RATE_HZ * 1000, np.histogram(lags_within(times[half == 0], times[half == 1], reach), bins=edges)[0], width=0.25, align='edge', color='gray')
axes[2].set_xlabel('lag between the halves (ms)')
fig.tight_layout()
fig.savefig(out, dpi=100)
