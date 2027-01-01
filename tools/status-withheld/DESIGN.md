# status-withheld design

Standalone local plugin prototype. This is not a formal decision of the Tongqi blueprint, nor is it part of D1 (taskchain).

## Scope and boundaries

- Read-only observation: does not modify, repair, import, or delete any input, and does not write any files.
- Does not parse record contents or output blob bytes. Does not treat the file-byte SHA-256 as a D1 record digest.
- The output is only an observation; it does not determine anomalies or indicate that anyone has authority to reassign, take over, restart, or terminate work.
- The order of the caller's arguments is the only ordering. Repeated paths are treated as independent positions, with indexes starting at 0. Does not sort by clock or file name.
- Depends only on the Python 3 standard library; does not import other plugins, use the network, or connect to a2a.
- Outputs deterministic JSON (with sorted object keys). Writes to stdout only after all inputs have been processed; Does not output a partial report if input fails.

## Purpose

Read-only list of top-level withheld entries filtered for each endpoint in each snapshot, grouped and counted for empty lists.

## Command

```bash
python3 status_withheld.py SNAPSHOT [SNAPSHOT ...]
```

## Input and rules

- Accepts three forms: a single AgentStatus schema v1 snapshot object, an array of snapshot objects, or a wrapper object containing only the agents key, {"agents": [...]}. An empty array and {"agents": []} are snapshots containing no endpoints. An object containing both agent_id and agents is treated as a single snapshot.
- Input must be a regular file containing UTF-8-encoded JSON. Rejects missing or unreadable input, invalid JSON, unsupported forms, the empty object {}, a missing or blank agent_id, the presence of schema that is not the strict integer 1, and duplicate agent_id values within the same file. Omitting schema is acceptable.
- At least 1 snapshot(s) are required. Any endpoint that appears counts as present, even if availability.effective is gone.
- Never outputs sensitive.*, runtime.pid, or runtime.started_at.
- Only the top-level withheld entries are read for each snapshot and each endpoint. If it is an array, only entries that are strings, do not start with "sensitive", and do not contain "sensitive." are retained; Otherwise, the filtered result is an empty array. The filtering rules are the same as those for status-visibility, case-sensitive.
- The filtered list maintains its original order and duplicate entries. Grouping requires the fully filtered list to be exactly the same; lists with different orders or repetition counts belong to different groups; Lists with different orders or repetition counts are considered separate groups.
- Empty lists include cases where the original list was empty, all entries were filtered out, withheld entries were missing, or the data is not an array. The counting unit is the number of endpoints, and repeated inputs to the same path will be counted separately.
- No reading, no comparison, and no output of sensitive.* content; These fields are not accessed after JSON parsing.
- Different from status-visibility: This plugin groups by the filtered withheld list and counts empty lists, without reporting whether each field exists.

## Output

Outputs deterministic JSON to stdout, with sorted object keys.

- inputs: input paths in caller order.
- snapshots: Each item contains index, path, agent_count, endpoints, groups, and empty_count. endpoints is sorted by agent_id; each item contains agent_id and filtered withheld. Groups contain withheld, endpoints (containing only agent_id), and count, arranged in dictionary order based on the withheld list.
- groups: All snapshots are grouped by the same filter list, with each item containing withheld, appearances (snapshot index and agent_id), and count.
- summary: snapshot_count, total_appearances, empty_count, nonempty_count, and group_count across all snapshots.

## Exit code

| Exit code | Meaning |
| --- | --- |
| 0 | Success; report printed |
| 1 | Any input is unreadable or cannot be processed; stdout is empty |
| 2 | Usage error; stdout is empty |

## Limitations

- Observes only local inputs provided by the caller; does not guarantee that multiple inputs form an atomic snapshot of the same moment during reading.
- Repeated occurrences of the same path still count as different positions; physical independence is not inferred.
