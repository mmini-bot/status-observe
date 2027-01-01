# status-coappear design

Standalone local plugin prototype. Read one or more locally stored snapshots of AgentStatus schema v1 in the order provided by the caller, and only observe which reported endpoints (`agent_id`) appear together in the same snapshot, as well as which endpoints have never appeared with other endpoints.

## Scope and boundaries

- The co-appearance is merely observed; it does not indicate that the two endpoints belong to the same process, are collaborating, or depend on each other, nor does it imply that anyone has the right to reassign, take over, restart, or terminate the work.
- If a `agent_id` is listed in the snapshot, it is still counted as appearing at that position even if `availability.effective` is `"gone"`.
- No field values are output; neither `runtime.pid`, `runtime.started_at`, nor any `sensitive.*` content are displayed. After JSON parsing, only `agent_id` is retained.
- The caller's parameter order is the sole ordering criterion; it is not based on timestamp, mtime, file name, or internal timestamps of the snapshot. Repeated paths are treated as independent positions, with indexes starting at 0.
- It relies solely on the Python 3 standard library, does not import other plugins, uses no network, does not interact with a2a, and is not part of taskchain.

## Input and validation

```bash
python3 status_coappear.py SNAPSHOT [SNAPSHOT ...]
```

It accepts the same three JSON formats and validation rules as `status-presence`:

1. Single snapshot object
2. Array of snapshot objects
3. Wrapper object containing only the `agents` key: `{"agents": [...]}`

It rejects missing/files, unreadable, non-UTF-8 files, invalid JSON, unsupported top-level formats, empty objects `{}`, missing or blank `agent_id`, `schema` that is not a strict integer `1`, and duplicate `agent_id` within a single file.

## Output

Deterministic JSON (object keys are output in dictionary order):

- `inputs`: a list of input paths recorded in the order of the caller.
- `snapshot_count`: Total number of positions.
- `positions`: The `index`, `path`, sorted `agent_ids`, and `count` for each position.
- `pairs`: A list of unordered pairs of `agent_id` values that appear together in at least one snapshot (represented as `[a, b]` in dictionary order), along with the `positions` list and their counts.
- `solo_only`: A sorted list of `agent_id` values that appear once but never together with any other endpoint in the same snapshot.
- `summary`: Number of distinct endpoints, pairs that appear together, and endpoints that appear alone.

## Exit code

| Exit code | Meaning |
| --- | --- |
| 0 | Success, output JSON to stdout. |
| 1 | Input reading or validation failed; stdout is empty, and stderr identifies the file and reason |
| 2 | Usage error (no parameters or unknown options). |
