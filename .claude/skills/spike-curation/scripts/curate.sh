#!/bin/bash
# Agent curation of one prepared sort into a new curation: curate.sh SORT CURATION OUT CAP_MILLION_TOKENS
# Starts a private curation app on port 8796 if none is running (its own list of sorts, apart from the pages people
# use), makes the empty curation (refused if the name exists: a curation is never rewritten), then runs the agents.
set -euo pipefail
sort=$1
curation=$2
out=$3
cap=$4
here=$(cd "$(dirname "$0")" && pwd -P)
python=$(cd "$here/../../../.." && pwd)/.venv/bin/python
test -f "$sort/curation/cache/display_density.npy"
mkdir -p "$out" "$HOME/.pixelbat/agent_home/.pixelbat"
if ! curl -s -o /dev/null localhost:8796/roots; then
    (cd "$here/../../../.." && HOME="$HOME/.pixelbat/agent_home" setsid nohup "$python" -m pixelbat.curation.server 8796 > "$out/app.log" 2>&1 < /dev/null &)
    until curl -s -o /dev/null localhost:8796/roots; do sleep 1; done
fi
if [ ! -f "$out/tokens.csv" ]; then
    curl -s -f -X POST localhost:8796/curation -d "{\"sort\": \"$sort\", \"name\": \"$curation\"}" > /dev/null
fi
"$python" "$here/run.py" "$sort" "$curation" "$out" "$cap"
