# status-progress-track design

Standalone local plugin prototype. This is not a formal decision of the Tongqi blueprint, nor is it part of D1 (taskchain).

## Scope and boundaries

- Read-only observation: does not modify, repair, import, or delete any input, and does not write any files.
- Does not parse record contents or output blob bytes. Does not treat the file-byte SHA-256 as a D1 record digest.
- The output is only an observation; it does not determine anomalies or indicate that anyone has authority to reassign, take over, restart, or terminate work.
- The order of the caller's arguments is the only ordering. Repeated paths are treated as independent positions, with indexes starting at 0. Does not sort by clock or file name.
- Depends only on the Python 3 standard library; does not import other plugins, use the network, or connect to a2a.
- Outputs deterministic JSON (with sorted object keys). Writes to stdout only after all inputs have been processed; Does not output a partial report if input fails.

## Purpose

Track `progress.phase` for each endpoint at each occurrence by caller order, and record changes, unchanged, and unknown steps.

## Command

```bash
python3 status_progress_track.py SNAPSHOT [SNAPSHOT ...]
```

## Input and rules

- Accept the same three formats as status-roster: a single AgentStatus schema v1 snapshot object, an array of snapshot objects, or a wrapping object containing only the `agents` key `{"agents": [...]}`. An empty array and `{"agents": []}` are snapshots without endpoints. An object containing both `agent_id` and `agents` is treated as a single snapshot.
- Input must be a regular file containing UTF-8-encoded JSON. Reject missing, unreadable, invalid JSON, unsupported formats, empty objects `{}`, missing or blank `agent_id`, `schema` entries that are not strictly integer 1, and duplicate `agent_id` within the same file. Omitting `schema` is acceptable.
- Do not output any other field values in the snapshot, except for those explicitly allowed above or below; never output `sensitive.*`, `runtime.pid`, or `runtime.started_at`.
- At least 1 snapshot(s) are required. Reads only `progress.phase` from endpoints: when `progress` is a JSON object and `phase` is a JSON string, records it unchanged and sets `phase_is_string` to true (an empty string is also a string). In other cases, record null; if `phase_is_string` is false.
- Compares only two adjacent occurrences of the same endpoint. When both sides are strings and different, mark it as changed; When both sides are the same, mark it as unchanged; If any side is not a string, it is marked as an unknown step. Do not compare earlier and later strings across unknown steps.
- Absences between two occurrences do not trigger observation; If an endpoint reappears after an intervening absence, compare it with the previous occurrence of that endpoint. Even if `availability.effective` is `gone`, it still counts as an occurrence.
- Only the `agent_id` and `phase` strings are output for the snapshot field values; `sensitive.*`, `runtime.pid`, `runtime.started_at`, and other field values are omitted.

## Output

Outputs deterministic JSON to stdout.

- `endpoints`: list of endpoints sorted by agent_id; each endpoint contains:
  - `appearances`: A list of `{index, phase, phase_is_string}`.
  - `steps`: Each sequential comparison step in order, `{from_index, to_index, status}`, where `status` can be `changed`, `unchanged`, or `unknown`.
  - `changes`: A list of `{from_index, to_index, before, after}`.
  - `unknown_steps`: A list of `{from_index, to_index, reason}`, with `reason` being `previous_phase_not_string`, `current_phase_not_string`, or `both_phases_not_string`.
  - `summary`: Counts of occurrences, strings and non-string `phase` occurrences, changes, unknown, and unchanged steps.
- `summary`: the total number of distinct endpoints and the sum of the above counts. The first occurrence does not generate a comparison step.

## Exit code

| Exit code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Any input is unreadable or fails validation; stdout is empty |
| 2 | Usage error |

## Limitations

- Observes only local inputs provided by the caller; does not guarantee that multiple inputs form an atomic snapshot of the same moment during reading.
- Repeated occurrences of the same path still count as different positions; physical independence is not inferred.

