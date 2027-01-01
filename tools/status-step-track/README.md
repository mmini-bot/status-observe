# status-step-track

The integer progress.step is tracked sequentially by the caller each time an endpoint appears, recording changes, unchanged status, and unknown observations. Depends only on the Python 3 standard library. See [DESIGN.md](DESIGN.md) for details.

## Approach

- Read-only observation: does not modify, repair, import, or delete inputs.
- Does not parse record contents or output blob bytes; The file-byte SHA-256 is not a D1 record digest.
- The results are only observations; they do not determine anomalies or grant permission to reassign, take over, restart, or terminate work.
- Does not import other plugins, use the network or a2a, and is not part of taskchain.

## Usage

```bash
python3 status_step_track.py SNAPSHOT [SNAPSHOT ...]
```

- inputs, snapshot_count: input paths in caller order and the number of snapshots.
- endpoints: sorted by agent_id. Each endpoint contains appearances (the index and observation of each occurrence), steps (from_index, to_index, status, where status is changed, unchanged, or unknown), changes (from_index, to_index, before, after, recording changes in step), unknown_steps (from_index, to_index, reason), and summary.
- summary: for each endpoint and overall, the number of occurrences, comparable and unknown observations, and comparisons that were changed, unknown, or unchanged; The overall summary also contains distinct_agent_count.
- appearances: each item contains index, step, step_is_integer, and state (integer, missing, or non_integer).

| Exit code | Meaning |
| --- | --- |
| 0 | Success; report printed |
| 1 | Any input is unreadable or cannot be processed; stdout is empty |
| 2 | Usage error; stdout is empty |

## Tests

Run in this directory:

```bash
python3 -B -m unittest discover -v
```
