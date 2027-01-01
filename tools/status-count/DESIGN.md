# status-count design

Standalone local plugin prototype. This is not a formal decision of the Tongqi blueprint, nor is it part of D1 (taskchain).

## Scope and boundaries

- Read-only observation: does not modify, repair, import, or delete any input, and does not write any files.
- Does not parse record contents or output blob bytes. Does not treat the file-byte SHA-256 as a D1 record digest.
- The output is only an observation; it does not determine anomalies or indicate that anyone has authority to reassign, take over, restart, or terminate work.
- The order of the caller's arguments is the only ordering. Repeated paths are treated as independent positions, with indexes starting at 0. Does not sort by clock or file name.
- Depends only on the Python 3 standard library; does not import other plugins, use the network, or connect to a2a.
- Outputs deterministic JSON (with sorted object keys). Writes to stdout only after all inputs have been processed; Does not output a partial report if input fails.

## Purpose

Read-only statistics of endpoint counts in each AgentStatus snapshot in caller order and summarize them.

## Command

```bash
python3 status_count.py SNAPSHOT [SNAPSHOT ...]
```

## Input and rules

- Accepts the same three forms as status-once and status-roster: a single AgentStatus schema v1 snapshot object, an array of snapshot objects, or a wrapper object containing only the agents key, {"agents": [...]}. An empty array and {"agents": []} are snapshots containing no endpoints. An object containing both agent_id and agents is treated as a single snapshot.
- Input must be a regular file containing UTF-8-encoded JSON. Rejects missing or unreadable input, invalid JSON, unsupported forms, the empty object {}, a missing or blank agent_id, the presence of schema that is not the strict integer 1, and duplicate agent_id values within the same file. Omitting schema is acceptable.
- At least 1 snapshot(s) are required. Any endpoint that appears counts as present, even if availability.effective is gone.
- Never outputs sensitive.*, runtime.pid, or runtime.started_at.
- Only output the count and input information provided by the caller; no snapshot field values, including agent_id, are displayed.
- Endpoints are distinguished by the original agent_id; When the same agent_id appears at different snapshot positions, it is counted multiple times; however, each distinct endpoint is counted only once.

## Output

Outputs deterministic JSON to stdout, with sorted object keys.

- inputs: input paths in caller order.
- snapshots: index, path, and agent_count (number of endpoints) for each snapshot.
- summary.snapshot_count: number of snapshots.
- summary.total_appearances: total number of endpoints across all snapshots.
- summary.distinct_agent_count: number of distinct endpoints across all snapshots.
- summary.min_agent_count, summary.max_agent_count: The minimum and maximum number of single snapshot endpoints.
- summary.empty_snapshot_count: The number of snapshots without endpoints.

## Exit code

| Exit code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Any input is unreadable or fails validation; stdout is empty |
| 2 | Usage error |

## Limitations

- Observes only local inputs provided by the caller; does not guarantee that multiple inputs form an atomic snapshot of the same moment during reading.
- Repeated occurrences of the same path still count as different positions; physical independence is not inferred.
