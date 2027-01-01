# status-once design

Standalone local plugin prototype. This is not a formal decision of the Tongqi blueprint, nor is it part of D1 (taskchain).

## Scope and boundaries

- Read-only observation: does not modify, repair, import, or delete any input, and does not write any files.
- Does not parse record contents or output blob bytes. Does not treat the file-byte SHA-256 as a D1 record digest.
- The output is only an observation; it does not determine anomalies or indicate that anyone has authority to reassign, take over, restart, or terminate work.
- The order of the caller's arguments is the only ordering. Repeated paths are treated as independent positions, with indexes starting at 0. Does not sort by clock or file name.
- Depends only on the Python 3 standard library; does not import other plugins, use the network, or connect to a2a.
- Outputs deterministic JSON (with sorted object keys). Writes to stdout only after all inputs have been processed; Does not output a partial report if input fails.

## Purpose

List the endpoints that appear only in a single snapshot position, along with their index and path, and aggregate endpoints that appear multiple times.

## Command

```bash
python3 status_once.py SNAPSHOT [SNAPSHOT ...]
```

## Input and rules

- Accept the same three formats as status-roster: a single AgentStatus schema v1 snapshot object, an array of snapshot objects, or a wrapping object containing only the `agents` key `{"agents": [...]}`. An empty array and `{"agents": []}` are snapshots without endpoints. An object containing both `agent_id` and `agents` is treated as a single snapshot.
- Input must be a regular file containing UTF-8-encoded JSON. Reject missing, unreadable, invalid JSON, unsupported formats, empty objects `{}`, missing or blank `agent_id`, `schema` entries that are not strictly integer 1, and duplicate `agent_id` within the same file. Omitting `schema` is acceptable.
- Do not output any other field values in the snapshot, except for those explicitly allowed above or below; never output `sensitive.*`, `runtime.pid`, or `runtime.started_at`.
- At least 1 snapshot(s) are required. Any endpoint that appears counts as present, even if `availability.effective` is `gone`.
- Endpoints that appear only in one snapshot position are listed under `once`, sorted by dictionary order of `agent_id`; Endpoints that appear in multiple positions are aggregated only.
- Only the agent_id is output for the snapshot field values.

## Output

Outputs deterministic JSON to stdout.

- `once`: Each item contains `agent_id`, the snapshot `index`, and the `path`.
- `snapshots`: Includes the index, path, and number of endpoints for each snapshot.
- `summary`: total number of distinct endpoints, number of endpoints appearing only once, number of endpoints appearing multiple times, total number of occurrences of endpoints appearing multiple times, and the number of repeatedly occurring endpoints distributed by occurrence count.

## Exit code

| Exit code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Any input is unreadable or fails validation; stdout is empty |
| 2 | Usage error |

## Limitations

- Observes only local inputs provided by the caller; does not guarantee that multiple inputs form an atomic snapshot of the same moment during reading.
- Repeated occurrences of the same path still count as different positions; physical independence is not inferred.

