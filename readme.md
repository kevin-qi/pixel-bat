# PixelBat

Spike sorting and curation of Neuropixels recordings for the lab: Kilosort 2.5 (Moser lab patch set) or Kilosort 4 on
Trodes recordings, a browser app to curate the sorts, and optional curation by Claude agents reviewed in the same app.

## Start here

- `SHARING.md`: installation and the whole workflow, sort to export.
- `pixelbat/sorting/README.md`: the sorting pipeline (Kilosort 2.5 build, Kilosort 4, outputs).
- `pixelbat/curation/README.md`: the curation app (what each view shows, export format, positions file).
- `pixelbat/curation/AGENTS.md`: how a program or agent logs its decisions so a person can review them.
- `.claude/skills/spike-curation/SKILL.md`: curation by Claude agents.

## Layout

| folder | what |
|---|---|
| `pixelbat/sorting/` | the sorters: `sort.py` (copy and edit per machine), Kilosort 2.5 with its MATLAB build, Kilosort 4 |
| `pixelbat/curation/` | the curation app (`pixelbat-curate`): prepare, curate, export; `checks/` holds verification scripts written for our data |
| `pixelbat/utils/` | Trodes export and file readers used by the sorters |
| `.claude/skills/spike-curation/` | agent curation: instructions, rules, runner and analysis tools |
| `legacy/`, `matlab/`, `demos/`, `pixelbat/kilosort4.py`, `pixelbat/*.ipynb` | the earlier route (Kilosort 3 in MATLAB, Trodes extraction scripts) and notebooks; not used by the above |
