# status-roster design

Standalone local plugin prototype. This is not a formal decision of the Tongqi blueprint, nor is it part of D1 (taskchain).

## Scope and boundaries

- Read-only observation: does not modify, repair, import, or delete any input, and does not write any files.
- No values of status fields, `runtime.pid`, `runtime.started_at`, or any `sensitive.*` content are output; After parsing JSON, only `agent_id` is retained.
- The output is only an observation; it does not determine anomalies or indicate that anyone has authority to reassign, take over, restart, or terminate work.
- The order of the caller's arguments is the only ordering. Repeated paths are treated as independent positions, with indexes starting at 0. Does not sort by clock or file name.
- Depends only on the Python 3 standard library; does not import other plugins, use the network, or connect to a2a.
- Outputs deterministic JSON (with sorted object keys). Writes to stdout only after all inputs have been processed; Does not output a partial report if input fails.

## Why this exists

Reads one or more locally saved AgentStatus schema v1 snapshot files in read-only mode, lists the endpoints (`agent_id`) appearing at each snapshot position and their count, and summarizes the position indexes and number of occurrences of each endpoint.

## Command

```bash
python3 status_roster.py SNAPSHOT [SNAPSHOT ...]
```

## Input and rules

- At least 1 snapshot file is required; 0 inputs result in a failure due to usage error (exit code 2).
- The accepted top-level JSON format matches `status-visibility`:
  - A single snapshot object (containing `agent_id`; If both `agent_id` and `agents` are present, it is treated as a single snapshot object);
  - An array of snapshot objects (an empty array `[]` is considered a valid snapshot with 0 endpoints);
  - A wrapping object `{"agents": [...]}` (`{"agents": []}` is also considered a valid snapshot with 0 endpoints).
- The following cases are rejected and exit with exit code 1 (stdout is empty):
  - Missing file, unreadable, not a regular file, or invalid UTF-8;
  - Invalid JSON;
  - Unsupported top-level format or invalid wrapping object;
  - An empty object `{}` (level 0 projection);
  - Missing `agent_id`, or `agent_id` is not a non-empty string;
  - The `schema` field appears but its value is not an exact integer `1` (omitting `schema` is allowed);
  - Duplicate `agent_id` values appear within the same file.
- An endpoint is counted as present as long as it appears in a snapshot, even if its `availability.effective` is `gone`.
- After parsing, only `agent_id` is retained; all other fields are discarded immediately and never included in the output.

## Output

Outputs a deterministic JSON report to stdout:

```json
{
  "endpoints": [
    {
      "agent_id": "agent-a",
      "appearance_count": 2,
      "positions": [0, 1]
    }
  ],
  "inputs": ["s0.json", "s1.json"],
  "snapshot_count": 2,
  "snapshots": [
    {
      "agent_count": 1,
      "agents": ["agent-a"],
      "index": 0,
      "path": "s0.json"
    }
  ],
  "summary": {
    "distinct_agent_count": 1,
    "snapshot_count": 2,
    "total_appearances": 2
  }
}
```

## Exit code

| Exit code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Any input is unreadable or fails validation; stdout is empty |
| 2 | Usage error (0 inputs, etc.) |

## Limitations

- Only static snapshot files locally saved are observed; endpoints are not polled in real time, nor is the online status between snapshots inferred.
- During the reading of multiple files, it is not guaranteed that they are atomic snapshots of the same moment; Duplicates of the same path are counted independently at each position.
