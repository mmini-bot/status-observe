# status-step-groups design

Standalone local plugin prototype. This is not a formal decision of the Tongqi blueprint, nor is it part of D1 (taskchain).

## Scope and boundaries

- Read-only observation: does not modify, repair, import, or delete any input, and does not write any files.
- Does not parse record contents or output blob bytes. Does not treat the file-byte SHA-256 as a D1 record digest.
- The output is only an observation; it does not determine anomalies or indicate that anyone has authority to reassign, take over, restart, or terminate work.
- The order of the caller's arguments is the only ordering. Repeated paths are treated as independent positions, with indexes starting at 0. Does not sort by clock or file name.
- Depends only on the Python 3 standard library; does not import other plugins, use the network, or connect to a2a.
- Outputs deterministic JSON (with sorted object keys). Writes to stdout only after all inputs have been processed; Does not output a partial report if input fails.

## Purpose

The read-only data is grouped by integer `progress.step` for each endpoint within each AgentStatus snapshot.

## Command

```bash
python3 status_step_groups.py SNAPSHOT [SNAPSHOT ...]
```

## Input and rules

- Accepts the same three forms as status-once and status-roster: a single AgentStatus schema v1 snapshot object, an array of snapshot objects, or a wrapper object containing only the agents key, {"agents": [...]}. An empty array and {"agents": []} are snapshots containing no endpoints. An object containing both agent_id and agents is treated as a single snapshot.
- Input must be a regular file containing UTF-8-encoded JSON. Rejects missing or unreadable input, invalid JSON, unsupported forms, the empty object {}, a missing or blank agent_id, the presence of schema that is not the strict integer 1, and duplicate agent_id values within the same file. Omitting schema is acceptable.
- At least 1 snapshot(s) are required. Any endpoint that appears counts as present, even if availability.effective is gone.
- Never outputs sensitive.*, runtime.pid, or runtime.started_at.
- Only when progress is a JSON object and its phase is a JSON string are entries grouped by the original phase string; an empty string is also a string. In all other cases (including missing values), place them in the non_string group without inferring or filling in the phase.
- Only when `progress` is a JSON object and `step` is a JSON integer (not a boolean) is it grouped by an exact integer `step`. Negative numbers and 0 are also integers.
- If progress is missing or is not an object, or if step is missing or is a boolean, string, floating-point number, null, array, or object, the endpoint goes into the non_integer group. JSON numbers with decimal parts or exponents (e.g., 1.0, 1e0) are treated as floats. `step` is not inferred or inferred by default, and no other fields are read in place of it.
- Each snapshot is grouped independently. Integer groups are sorted in ascending order based on the value of `step`, and within each group, `endpoints` are sorted lexicographically by `agent_id`. `endpoints` in `non_integer` also follow `agent_id` ordering.
- Only `agent_id` and the integer `step` are output for integer groups; Only `agent_id` is output for `non_integer` groups.
- This is a grouped view within each snapshot, without tracking changes across snapshots.

## Output

Outputs deterministic JSON to stdout, with sorted object keys.

- inputs: input paths in caller order.
- snapshots: Each snapshot contains index, path, agent_count, groups, and non_integer data.
- `snapshots[].groups`: Each occurrence of an integer `step` is a group containing `step`, `endpoints`, and `count`. Each item in endpoints contains only agent_id.
- `snapshots[].non_integer`: `endpoints` for missing or non-integer `step`s, containing `endpoints` and `count`; Each item in endpoints contains only agent_id. If there are no such endpoints, the list is empty and the count is 0. The step value is not output for this group.
- `summary`: `snapshot_count` (number of snapshots), `total_appearances` (total occurrences of endpoints), `distinct_agent_count` (number of distinct `agent_id`), `distinct_integer_step_count` (number of distinct integer `step`s across all snapshots), `integer_appearances`, and `non_integer_appearances` (number of occurrences of both types of endpoints).

## Exit code

| Exit code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Any input is unreadable or fails validation; stdout is empty |
| 2 | Usage error |

## Limitations

- Observes only local inputs provided by the caller; does not guarantee that multiple inputs form an atomic snapshot of the same moment during reading.
- Repeated occurrences of the same path still count as different positions; physical independence is not inferred.
