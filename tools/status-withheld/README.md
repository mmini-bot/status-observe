# status-withheld

Read-only list of top-level withheld entries filtered for each endpoint in each snapshot, grouped and counted for empty lists. Depends only on the Python 3 standard library. See [DESIGN.md](DESIGN.md) for details.

## Approach

- Read-only observation: does not modify, repair, import, or delete inputs.
- Does not parse record contents or output blob bytes; The file-byte SHA-256 is not a D1 record digest.
- The results are only observations; they do not determine anomalies or grant permission to reassign, take over, restart, or terminate work.
- Does not import other plugins, use the network or a2a, and is not part of taskchain.

## Usage

```bash
python3 status_withheld.py SNAPSHOT [SNAPSHOT ...]
```

- inputs: input paths in caller order.
- snapshots: Each item contains index, path, agent_count, endpoints, groups, and empty_count. endpoints is sorted by agent_id; each item contains agent_id and filtered withheld. Groups contain withheld, endpoints (containing only agent_id), and count, arranged in dictionary order based on the withheld list.
- groups: All snapshots are grouped by the same filter list, with each item containing withheld, appearances (snapshot index and agent_id), and count.
- summary: snapshot_count, total_appearances, empty_count, nonempty_count, and group_count across all snapshots.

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
