# status-level-track design

Standalone local plugin prototype. This is not a formal decision of the Tongqi blueprint, nor is it part of D1 (taskchain).

## Scope and boundaries

- Read-only observation: does not modify, repair, import, or delete any input, and does not write any files.
- Does not parse record contents or output blob bytes. Does not treat the file-byte SHA-256 as a D1 record digest.
- The output is only an observation; it does not determine anomalies or indicate that anyone has authority to reassign, take over, restart, or terminate work.
- The order of the caller's arguments is the only ordering. Repeated paths are treated as independent positions, with indexes starting at 0. Does not sort by clock or file name.
- Depends only on the Python 3 standard library; does not import other plugins, use the network, or connect to a2a.
- Outputs deterministic JSON (with sorted object keys). Writes to stdout only after all inputs have been processed; Does not output a partial report if input fails.

## Why this exists

Track, in read-only order by caller, each AgentStatus reporting endpoint’s top-level level declared at each occurrence and its changes.

## Command

```bash
python3 status_level_track.py SNAPSHOT [SNAPSHOT ...]
```

At least 1 input(s) are required.

## Input and rules

It accepts three formats: a single snapshot object, an array of snapshot objects, or a wrapping object containing only the agents key {"agents": [...]}.). An empty array and {"agents": []} are snapshots containing no endpoints. An object containing both agent_id and agents is treated as a single snapshot.

Rejects missing or unreadable files, non-UTF-8 input, invalid JSON, unsupported forms, the empty object {}, a missing or blank agent_id, the presence of schema that is not the strict integer 1, and duplicate agent_id values within the same file. Omitting schema is acceptable.

- When level is a JSON string, it is recorded as-is; if level_is_string is true (empty string is also a string), it remains the same. When missing or not a string, null is recorded; if level_is_string is false, null is used.
- Compares only two adjacent occurrences of the same endpoint. When both sides are strings and different, mark it as changed; When both sides are the same, mark it as unchanged; If either side is not a string, mark it as unknown step, and do not count as a change. Do not compare earlier and later strings across unknown steps.
- Absences between two occurrences do not trigger level observations; If an endpoint reappears after an intervening absence, compare it with the previous occurrence of that endpoint.
- Even if availability.effective is gone, it still counts as an occurrence.
- Except for the reported agent_id and the declared top-level level string, no field values are output; sensitive.*, runtime.pid, or runtime.started_at are not displayed.

## Output

- inputs, snapshot_count: input paths and the number of snapshots.
- endpoints: a list of endpoints sorted by agent_id, each endpoint containing:
  - appearances: a {index, level, level_is_string} list.
  - changes: a {from_index, to_index, before, after} list.
  - unknown_steps: a {from_index, to_index, reason} list. reason is either previous_level_not_string, current_level_not_string, or both_levels_not_string.
  - summary: occurrences, counts of string and non-string level values, number of changes, number of unknown steps, and number of unchanged steps.
- summary: the total number of distinct endpoints and the sum of the above counts.

## Exit code

| Exit code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Any input is unreadable or fails validation; stdout is empty |
| 2 | Usage error |

## Limitations

- Observes only local inputs provided by the caller; does not guarantee that multiple inputs form an atomic snapshot of the same moment during reading.
- Repeated occurrences of the same path still count as different positions; physical independence is not inferred.
