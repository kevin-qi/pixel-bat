#!/bin/bash
# Agent curation of one prepared sort into a new curation: curate.sh SORT CURATION OUT CAP_MILLION_TOKENS
# Starts a private curation app on port 8796 if none is running (its own list of sorts, apart from the pages people
# use), makes the curation (a name that exists is refused unless OUT is this run's own folder: a curation is never
# rewritten), then runs the agents. Run again with the same arguments to resume.
set -euo pipefail
sort=$(cd "$1" && pwd -P)
curation=$2
out=$3
cap=$4
here=$(cd "$(dirname "$0")" && pwd -P)
repository=$(cd "$here/../../../.." && pwd -P)
python=$repository/.venv/bin/python
test -f "$sort/curation/cache/display_density.npy" || { echo "not a prepared sort: $sort"; exit 1; }
mkdir -p "$out" "$HOME/.pixelbat/agent_home/.pixelbat"
if ! curl -s -m 5 -o /dev/null localhost:8796/roots; then
    (cd "$repository" && HOME="$HOME/.pixelbat/agent_home" setsid nohup "$python" -m pixelbat.curation.server 8796 > "$out/app.log" 2>&1 < /dev/null &)
    for second in $(seq 60); do
        if curl -s -m 5 -o /dev/null localhost:8796/roots; then break; fi
        sleep 1
    done
    curl -s -m 5 -o /dev/null localhost:8796/roots || { echo "the curation app did not start: see $out/app.log"; exit 1; }
fi
# The results folder belongs to one sort and curation
run="$sort $curation"
if [ -f "$out/run.txt" ]; then
    [ "$(cat "$out/run.txt")" = "$run" ] || { echo "$out holds another run: $(cat "$out/run.txt")"; exit 1; }
else
    [ -z "$(ls -A "$sort/curation/logs" 2>/dev/null)" ] || { echo "$sort has a curation: its owner moves it to curation/backup/ first"; exit 1; }
    curl -s -f -X POST localhost:8796/curation -d "{\"sort\": \"$sort\", \"name\": \"$curation\"}" > /dev/null
    echo "$run" > "$out/run.txt"
fi
"$python" "$here/run.py" "$sort" "$curation" "$out" "$cap"
