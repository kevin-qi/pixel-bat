"""Spike trains and features of a Kilosort sort folder for the investigation tools; everything is read only."""
import os

import numpy as np

RATE_HZ = 30000


def units_of(spec):
    """Original Kilosort clusters named by a unit spec: '257' or '257+827'."""
    return [int(part) for part in spec.split('+')]


def spike_table(sort):
    """Spike samples and clusters of the sort."""
    return np.load(os.path.join(sort, 'spike_times.npy')).ravel().astype(np.int64), np.load(os.path.join(sort, 'spike_clusters.npy')).ravel()


def rows_of(spike_clusters, clusters):
    """Spike rows of original clusters, in time order."""
    return np.flatnonzero(np.isin(spike_clusters, clusters))


def lags_within(a, b, reach):
    """Lags b - a in samples of every pair of spikes up to reach apart (a pair of the same spike left out)."""
    low, high = np.searchsorted(b, a - reach, side='left'), np.searchsorted(b, a + reach, side='right')
    index = np.repeat(np.arange(len(a)), high - low)
    partner = np.concatenate([np.arange(l, h) for l, h in zip(low, high)]) if len(a) else np.zeros(0, int)
    lags = b[partner] - a[index]
    return lags[lags != 0] if a is b else lags


def peak_channel(sort, cluster):
    """Channel index (row of channel_positions) where a cluster's unwhitened template is largest."""
    template = np.load(os.path.join(sort, 'templates.npy'), mmap_mode='r')[cluster] @ np.load(os.path.join(sort, 'whitening_mat_inv.npy'))
    return int(np.ptp(template, axis=0).argmax())
