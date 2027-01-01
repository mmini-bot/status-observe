# status-availability-track design

Standalone local plugin prototype. This is not a formal decision of the Tongqi blueprint, nor is it part of D1 (taskchain).

## Scope and boundaries

- Read-only observation: does not modify, repair, import, or delete any input, and does not write any files.
- Does not parse record contents or output blob bytes. Does not treat the file-byte SHA-256 as a D1 record digest.
- The output is only an observation; it does not determine anomalies or indicate that anyone has authority to reassign, take over, restart, or terminate work.
- The order of the caller's arguments is the only ordering. Repeated paths are treated as independent positions, with indexes starting at 0. Does not sort by clock or file name.
- Depends only on the Python 3 standard library; does not import other plugins, use the network, or connect to a2a.
- Outputs deterministic JSON (with sorted object keys). Writes to stdout only after all inputs have been processed; Does not output a partial report if input fails.

## Why this exists

It reads and tracks the availability.effective declaration and its changes for each occurrence of an AgentStatus reported endpoint in the order of the caller. It does not refer to the same field as status-level-track: there, we look at the top-level level, while here we look at the availability declaration.

## Command

```bash
python3 status_availability_track.py SNAPSHOT [SNAPSHOT ...]
```

At least 1 input(s) are required.

## Input and rules

It accepts three formats: a single snapshot object, an array of snapshot objects, or a wrapping object containing only the agents key {"agents": [...]}.). An empty array and {"agents": []} are snapshots containing no endpoints. An object containing both agent_id and agents is treated as a single snapshot.

Rejects missing or unreadable files, non-UTF-8 input, invalid JSON, unsupported forms, the empty object {}, a missing or blank agent_id, the presence of schema that is not the strict integer 1, and duplicate agent_id values within the same file. Omitting schema is acceptable.

- If availability is an object and effective is a JSON string, record it as is; when effective_is_string is true (an empty string is also considered a string). If availability is missing, is not an object, or effective is missing or not a string, record null; effective_is_string is false.
- Compares only two adjacent occurrences of the same endpoint. When both sides are strings and different, mark it as changed; When both sides are the same, mark it as unchanged; If either side is not a string, mark it as unknown step, and do not count as a change. Do not compare earlier and later strings across unknown steps.
- Absence periods between two occurrences do not result in availability observations; If an endpoint reappears after an intervening absence, compare it with the previous occurrence of that endpoint.
- Even if availability.effective is gone, it still counts as an occurrence.
- Except for the reported endpoint identifier agent_id and the declared availability.effective string, no field values are output; availability.since, sensitive.*, runtime.pid, or runtime.started_at are also not output.

## Output

- inputs, snapshot_count: input paths and the number of snapshots.
- endpoints: a list of endpoints sorted by agent_id, each endpoint containing:
  - appearances: a list of {index, effective, effective_is_string}.
  - changes: a {from_index, to_index, before, after} list.
  - unknown_steps: a {from_index, to_index, reason} list. reason is either previous_effective_not_string, current_effective_not_string, or both_effectives_not_string.
  - summary: occurrences, counts of string and non-string effective values, number of changes, number of unknown steps, and number of unchanged steps.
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
- agent_id only identifies the reported endpoint and does not prove that the same process instance appears twice.
