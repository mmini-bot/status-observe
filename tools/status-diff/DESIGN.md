# status-diff: A local read-only comparison tool for AgentStatus status snapshots

Status: standalone local plugin prototype. This is not a formal decision of the Tongqi blueprint, nor is it part of D1 (`taskchain`).

## Why it is made into a standalone plugin

In multi-agent collaboration chains, `agentstatus` is responsible for outputting status snapshots based on permission levels, while comparing "early seen states" and "later seen states" represents a natural, independent, and reusable read-only observation capability:

- **Decoupled from D1 (`taskchain`)**: Does not touch the record specifications, canonical encoding, binding format, TCB1 packaging, or signature verification.
- **Decoupled from `record-copies` / `copy-bundle` / `identity-map`**: Each handles its own tasks; no code integration is required, and they can evolve as independent open-source projects.
- **Decoupled from the network and `a2a`**: Only reads locally saved JSON files; no requests are sent, endpoints are not subscribed, and no alerts are issued.

## Core principle: Only reports differences; no decisions are made

This tool strictly distinguishes between **observing differences** and **governance decisions**:

1. **Seeing status does not equate to the right to reassign**: The tool only lists objective differences between fields, without issuing any reassign, restart, take-over, or termination commands.
2. **A difference is not itself an anomaly or a failure to perform a duty**: a change in `availability.effective` from `busy` to `stalled` or `gone`, or the disappearance of an agent from the set of snapshots, is only a factual difference between two local samples;**it does not automatically constitute an anomaly that requires interrupting and reporting to Mark**, nor does it mean that any party failed in its duty.
3. **`agent_id` only identifies the reported endpoint**: Aligning snapshots on both sides by `agent_id` simply indicates that both records contain the same endpoint ID.**It does not prove** that the two samples correspond to the same running process instance (for example, the same `agent_id` may still be used after restart or process replacement).
4. **No sensitive information is transmitted**: AgentStatus level 4 (`holder`) may contain `sensitive.*` fields (such as `conversation_summary`, `work_items`, `operator`). This tool does not read, compare, or copy any `sensitive.*` content into reports at all.

## Input and validation rules (Fail-Closed)

CLI:

```bash
python3 status_diff.py <earlier.json> <later.json>
```

Each input file allows three top-level JSON formats:

1. A single snapshot object: `{"schema": 1, "agent_id": "...", ...}`
2. An array of snapshot objects: `[{...}, {...}]`
3. A wrapping object: `{"agents": [{...}, {...}]}`

Other top-level forms (such as raw scalars, `{"agents": "bad"}`, or non-snapshot objects with unknown outer structures) are rejected uniformly.

In any of the following cases, fail with exit code `1`, **stdout remains empty**, and a clear reason is printed in stderr:

- The file does not exist, is unreadable, or is not in UTF-8 format.
- Illegal JSON.
- An empty object `{}` at Level 0 (whether it is a single file itself or an element within an array).
- Missing `agent_id`, or `agent_id` is not a non-empty string
- The snapshot contains the `schema` field whose value is not the integer `1` (bool values `true`, strings `"1"`, `null`, and `2` are all rejected).
- Duplicate `agent_id` values appear within the same input file.

Incorrect command-line argument usage retains the `argparse` default exit code `2`. When comparison succeeds (regardless of whether there is a difference), return exit code `0` uniformly.

## Comparison fields and ignore rules

Based on the AgentStatus schema v1 (frozen contract):

### 7 non-fluctuant fields involved in comparison

| Field path | Minimum permission level | Description |
| --- | --- | --- |
| `availability.effective` | `presence` (1) | `unknown` / `available` / `busy` / `stalled` / `unresponsive` / `unobserved` / `gone` |
| `availability.since` | `presence` (1) | Start time of the current valid state (RFC 3339) |
| `availability.process` | `progress` (2) | `running` / `gone` / `unknown` |
| `availability.hang_suspected` | `progress` (2) | Boolean value |
| `progress.phase` | `progress` (2) | Optional stage name |
| `progress.step` | `progress` (2) | Optional number of steps |
| `progress.steps_total` | `progress` (2) | Optional total steps |

### Explicitly ignored fields

- **Mutable counters**: `availability.heartbeat_age_ms`, `progress.last_progress_age_ms`, `runtime.rss_bytes`. They naturally change over time or memory and are not considered meaningful state changes.
- **Other non-comparable fields**: `runtime.*`, `level`, `withheld`, `withheld_reason`, `schema` and unknown optional fields allowed by schema v1.
- **Sensitive fields**: `sensitive.*` (never read, never appear in output).

## Categorization semantics and `not_comparable` rules

All output lists are sorted in a definite dictionary order:

- **`appeared`**: `agent_id` that appears only in `later`.
- **`disappeared`**: `agent_id` that appears only in `earlier`.
- **`changed`**: Present on both sides, and at least one comparable field value provided on both sides is different (strictly distinguish type and value, for example boolean `false` is not equal to integer `0`). Each change item includes `field`, `before`, and `after`.
- **`unchanged`**: Present on both sides, there is at least one comparable field that is exactly equal between both sides, and there are no omitted or unavailable comparable fields on either side.
- **`not_comparable`**: Present on both sides, but:
  - A comparable field appears only on one side while being omitted on the other (typical scenario: one side has a `presence` permission snapshot, and the other side has a `progress`/`runtime`/`holder` permission snapshot, or an optional field is masked/omitted); **Omitted fields on one side are never classified as `changed`;**; Or
  - The snapshot lacks a `availability` object, `availability`/`progress` is not an object, or the field value is an invalid `null`, making reliable comparison impossible.

If the same `agent_id` has changed in some common fields and, at the same time, other fields are omitted on one side because of different permissions, then:
- The actual change in common fields is recorded as `changed` (including only the truly comparable change fields);
- The omitted field on one side is recorded as `not_comparable`;
- Not recorded in `unchanged`.

## Limitations

- Only performs offline comparison of two static local snapshots, without tracking multi-hop history or timeline.
- Matches only by `agent_id`; does not verify instance identity (does not compare `runtime.pid` or `runtime.started_at` to determine if a restart occurred).
- If the snapshot omits the `schema` field, rejection occurs only when `schema` exists and is not an integer `1`; The complete production snapshot should still follow AgentStatus schema v1, always carrying `schema: 1`.
- No semantic-level health or alert grading assessment is performed on the input.
