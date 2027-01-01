# status-sequence design

Standalone local plugin prototype. This is not a formal decision of the Tongqi blueprint, nor is it part of D1 (taskchain).

## Scope and boundaries

- Read-only observation: does not modify, repair, import, or delete any input, and does not write any files.
- Does not parse record contents or output blob bytes. Does not treat the file-byte SHA-256 as a D1 record digest.
- The output is only an observation; it does not determine anomalies or indicate that anyone has authority to reassign, take over, restart, or terminate work.
- The order of the caller's arguments is the only ordering. Repeated paths are treated as independent positions, with indexes starting at 0. Does not sort by clock or file name.
- Depends only on the Python 3 standard library; does not import other plugins, use the network, or connect to a2a.
- Outputs deterministic JSON (with sorted object keys). Writes to stdout only after all inputs have been processed; Does not output a partial report if input fails.

## Purpose

Read-only comparison of adjacent `AgentStatus` snapshots in caller order, listing retained, appeared, and disappeared endpoints.

## Command

```bash
python3 status_sequence.py SNAPSHOT SNAPSHOT [SNAPSHOT ...]
```

## Input and rules

- Accepts three forms: a single AgentStatus schema v1 snapshot object, an array of snapshot objects, or a wrapper object containing only the agents key, {"agents": [...]}. An empty array and {"agents": []} are snapshots containing no endpoints. An object containing both agent_id and agents is treated as a single snapshot.
- Input must be a regular file containing UTF-8-encoded JSON. Rejects missing or unreadable input, invalid JSON, unsupported forms, the empty object {}, a missing or blank agent_id, the presence of schema that is not the strict integer 1, and duplicate agent_id values within the same file. Omitting schema is acceptable.
- At least 2 snapshot(s) are required. Any endpoint that appears counts as present, even if availability.effective is gone.
- Never outputs sensitive.*, runtime.pid, or runtime.started_at.
- Only adjacent positions (i, i+1) are compared. N snapshots yield N-1 pairs. "Earlier" and "later" refer to the order provided by the caller.
- `retained` is the `agent_id` present in both snapshots; appeared is the agent_id that exists in the later document but not in the previous one; disappeared is the agent_id that exists in the previous document but not in the next one. All lists are sorted lexicographically by agent_id.
- Whether it appears does not depend on the values of other fields; availability.effective is still considered to have appeared when it is gone. Only the agent_id is output for the snapshot field values.
- Unlike status-timeline, this plugin does not compare field changes for the same endpoint.

## Output

Outputs deterministic JSON to stdout, with sorted object keys.

- inputs: input paths in caller order.
- snapshots: Each snapshot contains index, path, and agent_count.
- pairs: Each adjacent pair contains earlier_index, later_index, earlier_path, later_path, retained, appeared, disappeared, and three types of counts.
- summary: snapshot_count, pair_count, retained_count, appeared_count, disappeared_count (the sum of these three types across all adjacent pairs), and different_pair_count (the number of adjacent pairs with a different set of endpoints).

## Exit code

| Exit code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Any input is unreadable or fails validation; stdout is empty |
| 2 | Usage error |

## Limitations

- Observes only local inputs provided by the caller; does not guarantee that multiple inputs form an atomic snapshot of the same moment during reading.
- Repeated occurrences of the same path still count as different positions; physical independence is not inferred.
- Appearance and disappearance only describe the difference in sets within a given sequence; the actual start or stop of endpoints is not inferred.
