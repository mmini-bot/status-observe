# status-availability-groups design

Standalone local plugin prototype. This is not a formal decision of the Tongqi blueprint, nor is it part of D1 (taskchain).

## Scope and boundaries

- Read-only observation: does not modify, repair, import, or delete any input, and does not write any files.
- Does not parse record contents or output blob bytes. Does not treat the file-byte SHA-256 as a D1 record digest.
- The output is only an observation; it does not determine anomalies or indicate that anyone has authority to reassign, take over, restart, or terminate work.
- The order of the caller's arguments is the only ordering. Repeated paths are treated as independent positions, with indexes starting at 0. Does not sort by clock or file name.
- Depends only on the Python 3 standard library; does not import other plugins, use the network, or connect to a2a.
- Outputs deterministic JSON (with sorted object keys). Writes to stdout only after all inputs have been processed; Does not output a partial report if input fails.

## Purpose

Read-only grouping within each AgentStatus snapshot by the endpoint's availability.effective.

## Command

```bash
python3 status_availability_groups.py SNAPSHOT [SNAPSHOT ...]
```

## Input and rules

- Accepts three forms: a single AgentStatus schema v1 snapshot object, an array of snapshot objects, or a wrapper object containing only the agents key, {"agents": [...]}. An empty array and {"agents": []} are snapshots containing no endpoints. An object containing both agent_id and agents is treated as a single snapshot.
- Input must be a regular file containing UTF-8-encoded JSON. Rejects missing or unreadable input, invalid JSON, unsupported forms, the empty object {}, a missing or blank agent_id, the presence of schema that is not the strict integer 1, and duplicate agent_id values within the same file. Omitting schema is acceptable.
- At least 1 snapshot(s) are required. Any endpoint that appears counts as present, even if availability.effective is gone.
- Never outputs sensitive.*, runtime.pid, or runtime.started_at.
- Only when availability is a JSON object and effective is a JSON string, group by the original effective string; an empty string is still a string. Other cases (including missing values) are placed in the non_string group without inference or value reconstruction.
- Each snapshot is grouped independently. Strings are case-sensitive; whitespace and Unicode characters are preserved, and grouping is based on exact equality of the original text. String groups are ordered lexicographically by effective, and within each group, endpoints are ordered lexicographically by agent_id.
- For snapshot field values, only the `agent_id` and `availability.effective` strings are output; other availability fields are omitted.
- This is a group view within each snapshot, different from the status-availability-track across snapshots.

## Output

Outputs deterministic JSON to stdout, with sorted object keys.

- inputs: input paths in caller order.
- snapshots: each snapshot contains index, path, agent_count, groups, and non_string.
- snapshots[].groups: Groups of string values that appear, including effective, endpoints, and count. Each item in endpoints contains only agent_id.
- snapshots[].non_string: endpoints with missing or non-string values, containing endpoints and count; If there are no such endpoints, the list is empty and the count is 0. The effective value is not output for this group.
- summary: snapshot_count, total_appearances, distinct_agent_count, distinct_string_effective_count, string_appearances, and non_string_appearances.

## Exit code

| Exit code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Any input is unreadable or fails validation; stdout is empty |
| 2 | Usage error |

## Limitations

- Observes only local inputs provided by the caller; does not guarantee that multiple inputs form an atomic snapshot of the same moment during reading.
- Repeated occurrences of the same path still count as different positions; physical independence is not inferred.
