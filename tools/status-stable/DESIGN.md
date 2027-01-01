# status-stable design

Standalone local plugin prototype. This is not a formal decision of the Tongqi blueprint, nor is it part of D1 (taskchain).

## Scope and boundaries

- Read-only observation: does not modify, repair, import, or delete any input, and does not write any files.
- Does not parse record contents or output blob bytes. Does not treat the file-byte SHA-256 as a D1 record digest.
- The output is only an observation; it does not determine anomalies or indicate that anyone has authority to reassign, take over, restart, or terminate work.
- The order of the caller's arguments is the only ordering. Repeated paths are treated as independent positions, with indexes starting at 0. Does not sort by clock or file name.
- Depends only on the Python 3 standard library; does not import other plugins, use the network, or connect to a2a.
- Outputs deterministic JSON (with sorted object keys). Writes to stdout only after all inputs have been processed; Does not output a partial report if input fails.

## Purpose

The read-only check determines whether seven comparable fields between multiple appearances remain unchanged for each endpoint, categorizing them into stable, changing, and insufficiently observed groups.

## Command

```bash
python3 status_stable.py SNAPSHOT [SNAPSHOT ...]
```

## Input and rules

- Accepts three forms: a single AgentStatus schema v1 snapshot object, an array of snapshot objects, or a wrapper object containing only the agents key, {"agents": [...]}. An empty array and {"agents": []} are snapshots containing no endpoints. An object containing both agent_id and agents is treated as a single snapshot.
- Input must be a regular file containing UTF-8-encoded JSON. Rejects missing or unreadable input, invalid JSON, unsupported forms, the empty object {}, a missing or blank agent_id, the presence of schema that is not the strict integer 1, and duplicate agent_id values within the same file. Omitting schema is acceptable.
- At least 1 snapshot(s) are required. Any endpoint that appears counts as present, even if availability.effective is gone.
- Never outputs sensitive.*, runtime.pid, or runtime.started_at.
- There are only seven comparable fields: availability.effective, availability.since, availability.process, availability.hang_suspected, progress.phase, progress.step, progress.steps_total. Subfields are considered present when the parent field is a JSON object that contains the corresponding keys.
- Compares only two adjacent occurrences of the same endpoint. When an endpoint is absent in between appearances, comparison is made with its last appearance; no separate pairwise comparisons are performed for earlier occurrences of the same endpoint.
- Only fields present on both sides are compared. When one side exists while the other is omitted, it is not considered a change, but recorded as not_comparable. Fields omitted on both sides are not recorded item by item.
- When both sides exist, including explicit JSON null, they are strictly compared based on value and type. Boolean values are not equal to numbers, and integer types are different from floating-point types. Explicit null is different from omission, unlike status-diff that treats null as an incomparable value.
- Endpoints that appear only once enter "insufficient". Endpoints that appear twice or more, with no comparable field differences between adjacent occurrences, enter "stable"; Otherwise, they enter "changed". If the value is restored to its original state after changing, it is still counted as "changed".
- Other fields (including mutable fields, sensitive.*, and runtime.*) are not involved in comparison. The report only outputs agent_id, field name, position, and category, without the values of comparable fields, and never outputs sensitive.*, runtime.pid, or runtime.started_at.
- All three groups are sorted internally by dictionary order of agent_id. The difference is merely an observation.

## Output

Outputs deterministic JSON to stdout, with sorted object keys.

- inputs: input paths in caller order.
- snapshots: Each snapshot contains index, path, and agent_count.
- compared_fields: The seven field names that participate in comparison.
- stable, changed, insufficient: three mutually exclusive groups. Each item contains agent_id, present_indexes, appearance_count, compared_field_count (number of fields actually compared), and not_comparable.
- not_comparable: records omitted on one side, including field, from_index, to_index, and reason (omitted_in_later or omitted_in_earlier).
- In the changed group, each item also includes changed_fields (field names with differences, deduplicated and sorted) and changes (field, from_index, to_index for each difference).
- summary: snapshot_count, distinct_agent_count, and individual counts for each of the three groups.

## Exit code

| Exit code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Any input is unreadable or fails validation; stdout is empty |
| 2 | Usage error |

## Limitations

- Observes only local inputs provided by the caller; does not guarantee that multiple inputs form an atomic snapshot of the same moment during reading.
- Repeated occurrences of the same path still count as different positions; physical independence is not inferred.
- stable only indicates that no differences were observed between actually comparable fields in adjacent occurrences. If a field is omitted in the middle, the values before and after omission cannot be directly compared; When there are no comparable fields at all, it may also be classified as stable; consider both compared_field_count and not_comparable when reading.
