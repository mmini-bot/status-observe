# status-roster

Read only one or more locally saved AgentStatus schema v1 snapshot files; list the `agent_id` entries at each snapshot position, along with the position index and count for each endpoint; After parsing, only `agent_id` is retained; no status values or sensitive fields are output. Depends only on the Python 3 standard library. See [DESIGN.md](DESIGN.md) for details.

## Approach

- Read-only observation: does not modify, repair, import, or delete inputs.
- Do not output field values, `runtime.pid`, `runtime.started_at`, or any `sensitive.*` content.
- The results are only observations; they do not determine anomalies or grant permission to reassign, take over, restart, or terminate work.
- Does not import other plugins, use the network or a2a, and is not part of taskchain.

## Usage

```bash
python3 status_roster.py SNAPSHOT [SNAPSHOT ...]
```

| Exit code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Any input is unreadable or fails validation; stdout is empty |
| 2 | Usage error |

## Tests

```bash
python3 -m unittest discover -s . -v
```
