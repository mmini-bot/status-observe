# status-steps-total-groups

It reads-onlyly groups endpoints within each AgentStatus snapshot based on the integer progress.steps_total, with the unknown group listed separately. Depends only on the Python 3 standard library. See [DESIGN.md](DESIGN.md) for details.

## Approach

- Read-only observation: does not modify, repair, import, or delete inputs.
- Does not parse record contents or output blob bytes; The file-byte SHA-256 is not a D1 record digest.
- The results are only observations; they do not determine anomalies or grant permission to reassign, take over, restart, or terminate work.
- Does not import other plugins, use the network or a2a, and is not part of taskchain.

## Usage

```bash
python3 status_steps_total_groups.py SNAPSHOT [SNAPSHOT ...]
```

- inputs: input paths in caller order.
- snapshots: each item contains index, path, agent_count, groups, and unknown.
- groups: one group per integer, containing steps_total, endpoints (containing only agent_id), and count.
- unknown: Unknown observation group, including endpoints and count; If there are no such endpoints, the list is empty and the count is 0.
- summary: `snapshot_count`, `total_appearances`, `distinct_agent_count`, `distinct_integer_steps_total_count`, `integer_appearances`, and `unknown_appearances`.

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
