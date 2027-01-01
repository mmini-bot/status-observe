# status-steps-total-groups design

Standalone local plugin prototype. This is not a formal decision of the Tongqi blueprint, nor is it part of D1 (taskchain).

## Scope and boundaries

- Read-only observation: does not modify, repair, import, or delete any input, and does not write any files.
- Does not parse record contents or output blob bytes. Does not treat the file-byte SHA-256 as a D1 record digest.
- The output is only an observation; it does not determine anomalies or indicate that anyone has authority to reassign, take over, restart, or terminate work.
- The order of the caller's arguments is the only ordering. Repeated paths are treated as independent positions, with indexes starting at 0. Does not sort by clock or file name.
- Depends only on the Python 3 standard library; does not import other plugins, use the network, or connect to a2a.
- Outputs deterministic JSON (with sorted object keys). Writes to stdout only after all inputs have been processed; Does not output a partial report if input fails.

## Purpose

It reads-onlyly groups endpoints within each AgentStatus snapshot based on the integer progress.steps_total, with the unknown group listed separately.

## Command

```bash
python3 status_steps_total_groups.py SNAPSHOT [SNAPSHOT ...]
```

## Input and rules

- Accepts three forms: a single AgentStatus schema v1 snapshot object, an array of snapshot objects, or a wrapper object containing only the agents key, {"agents": [...]}. An empty array and {"agents": []} are snapshots containing no endpoints. An object containing both agent_id and agents is treated as a single snapshot.
- Input must be a regular file containing UTF-8-encoded JSON. Rejects missing or unreadable input, invalid JSON, unsupported forms, the empty object {}, a missing or blank agent_id, the presence of schema that is not the strict integer 1, and duplicate agent_id values within the same file. Omitting schema is acceptable.
- At least 1 snapshot(s) are required. Any endpoint that appears counts as present, even if availability.effective is gone.
- Never outputs sensitive.*, runtime.pid, or runtime.started_at.
- Groups are only done when progress is a JSON object and steps_total is a strict JSON integer. Negative numbers and 0 are also integers; Boolean values are not integers.
- If progress is missing or not an object, or if steps_total is missing, a boolean value, a string, a float (including 1.0 and 1e0), null, an array, or an object, it enters the unknown group. No progress.step or other fields are used as a substitute.
- Each snapshot is grouped independently. Integer groups are sorted in ascending numerical order, and endpoints within each group are sorted lexicographically by agent_id. This is different from status-step-groups grouped by progress.step.

## Output

Outputs deterministic JSON to stdout, with sorted object keys.

- inputs: input paths in caller order.
- snapshots: each item contains index, path, agent_count, groups, and unknown.
- groups: one group per integer, containing steps_total, endpoints (containing only agent_id), and count.
- unknown: Unknown observation group, including endpoints and count; If there are no such endpoints, the list is empty and the count is 0.
- summary: `snapshot_count`, `total_appearances`, `distinct_agent_count`, `distinct_integer_steps_total_count`, `integer_appearances`, and `unknown_appearances`.

## Exit code

| Exit code | Meaning |
| --- | --- |
| 0 | Success; report printed |
| 1 | Any input is unreadable or cannot be processed; stdout is empty |
| 2 | Usage error; stdout is empty |

## Limitations

- Observes only local inputs provided by the caller; does not guarantee that multiple inputs form an atomic snapshot of the same moment during reading.
- Repeated occurrences of the same path still count as different positions; physical independence is not inferred.
