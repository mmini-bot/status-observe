# status-coappear

In caller order, observes in read-only mode which `agent_id` values appear together in local AgentStatus schema v1 snapshots, listing the endpoints present at each position, unordered pairs of endpoints that appear together and their positions, and endpoints that never appear alongside any other endpoint. Depends only on the Python 3 standard library.

## Approach

- The co-occurrence observed is just a view; it does not imply the same process, collaboration relationship, or assignment permissions.
- `availability.effective = "gone"` is still counted as an occurrence.
- Do not output field values, `runtime.pid`, `runtime.started_at`, or any `sensitive.*` content.
- Not part of taskchain; does not import other plugins or use the network or a2a.

## Usage

```bash
python3 status_coappear.py SNAPSHOT [SNAPSHOT ...]
```

| Exit code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Input reading or validation failed; stdout is empty |
| 2 | Usage error |

## Tests

```bash
python3 -m unittest discover -s . -v
```
