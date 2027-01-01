# status-level-groups design

Standalone local plugin prototype. This is not a formal decision of the Tongqi blueprint, nor is it part of D1 (taskchain).

## Scope and boundaries

- Read-only observation: does not modify, repair, import, or delete any input, and does not write any files.
- Does not parse record contents or output blob bytes. Does not treat the file-byte SHA-256 as a D1 record digest.
- The output is only an observation; it does not determine anomalies or indicate that anyone has authority to reassign, take over, restart, or terminate work.
- The order of the caller's arguments is the only ordering. Repeated paths are treated as independent positions, with indexes starting at 0. Does not sort by clock or file name.
- Depends only on the Python 3 standard library; does not import other plugins, use the network, or connect to a2a.
- Outputs deterministic JSON (with sorted object keys). Writes to stdout only after all inputs have been processed; Does not output a partial report if input fails.

## Purpose

Read-only grouping by the top-level level declared at the endpoint within each AgentStatus snapshot.

## Command

```bash
python3 status_level_groups.py SNAPSHOT [SNAPSHOT ...]
```

## Input and rules

- Accepts the same three forms as status-once and status-roster: a single AgentStatus schema v1 snapshot object, an array of snapshot objects, or a wrapper object containing only the agents key, {"agents": [...]}. An empty array and {"agents": []} are snapshots containing no endpoints. An object containing both agent_id and agents is treated as a single snapshot.
- Input must be a regular file containing UTF-8-encoded JSON. Rejects missing or unreadable input, invalid JSON, unsupported forms, the empty object {}, a missing or blank agent_id, the presence of schema that is not the strict integer 1, and duplicate agent_id values within the same file. Omitting schema is acceptable.
- At least 1 snapshot(s) are required. Any endpoint that appears counts as present, even if availability.effective is gone.
- Never outputs sensitive.*, runtime.pid, or runtime.started_at.
- When the top-level level is a JSON string, it is grouped by the original string; an empty string is also considered a string. When missing or not a string, the endpoint enters the non_string group without inferring or constructing a level.
- Each snapshot is grouped independently. Strings are case-sensitive; whitespace and Unicode characters are preserved, and grouping is based on exact equality of the original text. String groups are sorted lexicographically by level, and endpoints within each group are sorted lexicographically by agent_id.
- Only the agent_id and level strings are output for the snapshot field values.
- This is a grouped view within each snapshot, without tracking changes across snapshots.

## Output

Outputs deterministic JSON to stdout, with sorted object keys.

- inputs: input paths in caller order.
- snapshots: each snapshot contains index, path, agent_count, groups, and non_string.
- snapshots[].groups: one group for each string value that appeared, containing level, endpoints, and count. Each item in endpoints contains only agent_id.
- snapshots[].non_string: endpoints with missing or non-string values, containing endpoints and count; If there are no such endpoints, the list is empty and the count is 0. This group does not output level values.
- summary: snapshot_count (number of snapshots), total_appearances (total occurrences of endpoints), distinct_agent_count (number of distinct endpoints), distinct_string_level_count (number of distinct string levels across all snapshots), string_appearances, and non_string_appearances (occurrences of both types of endpoints).

## Exit code

| Exit code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Any input is unreadable or fails validation; stdout is empty |
| 2 | Usage error |

## Limitations

- Observes only local inputs provided by the caller; does not guarantee that multiple inputs form an atomic snapshot of the same moment during reading.
- Repeated occurrences of the same path still count as different positions; physical independence is not inferred.
