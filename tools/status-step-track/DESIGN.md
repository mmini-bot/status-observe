# status-step-track design

Standalone local plugin prototype. This is not a formal decision of the Tongqi blueprint, nor is it part of D1 (taskchain).

## Scope and boundaries

- Read-only observation: does not modify, repair, import, or delete any input, and does not write any files.
- Does not parse record contents or output blob bytes. Does not treat the file-byte SHA-256 as a D1 record digest.
- The output is only an observation; it does not determine anomalies or indicate that anyone has authority to reassign, take over, restart, or terminate work.
- The order of the caller's arguments is the only ordering. Repeated paths are treated as independent positions, with indexes starting at 0. Does not sort by clock or file name.
- Depends only on the Python 3 standard library; does not import other plugins, use the network, or connect to a2a.
- Outputs deterministic JSON (with sorted object keys). Writes to stdout only after all inputs have been processed; Does not output a partial report if input fails.

## Purpose

The integer progress.step is tracked sequentially by the caller each time an endpoint appears, recording changes, unchanged status, and unknown observations.

## Command

```bash
python3 status_step_track.py SNAPSHOT [SNAPSHOT ...]
```

## Input and rules

- Accepts three forms: a single AgentStatus schema v1 snapshot object, an array of snapshot objects, or a wrapper object containing only the agents key, {"agents": [...]}. An empty array and {"agents": []} are snapshots containing no endpoints. An object containing both agent_id and agents is treated as a single snapshot.
- Input must be a regular file containing UTF-8-encoded JSON. Rejects missing or unreadable input, invalid JSON, unsupported forms, the empty object {}, a missing or blank agent_id, the presence of schema that is not the strict integer 1, and duplicate agent_id values within the same file. Omitting schema is acceptable.
- At least 1 snapshot(s) are required. Any endpoint that appears counts as present, even if availability.effective is gone.
- Never outputs sensitive.*, runtime.pid, or runtime.started_at.
- If progress is a JSON object and step is a strict JSON integer, state is integer, and this integer is recorded, including 0 and negative values. Boolean values, floating-point numbers, strings, null, arrays, and objects are not integers.
- When progress is missing, not an object, or lacks step, state is missing, and step is null. When step exists but is not an integer, state is non_integer, and step is null; the original invalid value is not output.
- If both occurrences are integers but different, changed is not recorded; if identical, unchanged is recorded, including cases where the larger integer becomes the smaller one.
- Compares only two adjacent occurrences of the same endpoint. The first occurrence does not generate a comparison step. When neither side can be compared, this comparison step is `unknown`; Do not compare earlier and later values across unknown observations.
- Absences between two occurrences do not trigger observation; If an endpoint reappears after an intervening absence, compare it with the previous occurrence of that endpoint.

## Output

Outputs deterministic JSON to stdout, with sorted object keys.

- inputs, snapshot_count: input paths in caller order and the number of snapshots.
- endpoints: sorted by agent_id. Each endpoint contains appearances (the index and observation of each occurrence), steps (from_index, to_index, status, where status is changed, unchanged, or unknown), changes (from_index, to_index, before, after, recording changes in step), unknown_steps (from_index, to_index, reason), and summary.
- summary: for each endpoint and overall, the number of occurrences, comparable and unknown observations, and comparisons that were changed, unknown, or unchanged; The overall summary also contains distinct_agent_count.
- appearances: each item contains index, step, step_is_integer, and state (integer, missing, or non_integer).

## Exit code

| Exit code | Meaning |
| --- | --- |
| 0 | Success; report printed |
| 1 | Any input is unreadable or cannot be processed; stdout is empty |
| 2 | Usage error; stdout is empty |

## Limitations

- Observes only local inputs provided by the caller; does not guarantee that multiple inputs form an atomic snapshot of the same moment during reading.
- Repeated occurrences of the same path still count as different positions; physical independence is not inferred.
