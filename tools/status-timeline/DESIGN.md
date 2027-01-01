# status-timeline design

Standalone local plugin prototype. Reads a series of locally stored AgentStatus schema v1 snapshots in the order provided by the caller, reports observed changes between each adjacent pair of files, and describes the observation trajectory for each endpoint.

## Scope and boundaries

- The differences reported are merely observations and not judgments.
- Seeing a status does not grant authority to reassign, take over, restart, or terminate work.
- The difference itself is not an anomaly, nor does it indicate failure.
- `agent_id` only identifies the reporting endpoint; it does not prove that all observations correspond to the same process instance. This tool does not read or output `runtime.pid` or `runtime.started_at`.
- Reads only locally saved input files and does not modify inputs; Does not use the network, interact with a2a, or process D1 record formats.
- This project is not part of taskchain, and it does not modify status-diff. At runtime, does not import or depend on other plugins and uses only the Python 3 standard library.
- Does not read, compare, or output `sensitive.*` content.

## Input and validation

```bash
python3 status_timeline.py SNAPSHOT [SNAPSHOT ...]
```

At least two files are required; otherwise, it is a usage error, with exit code 2 and an empty stdout.

The order of parameters provided by the caller matches the timeline sequence. Sorting is not based on the clock, file modification time, file name, or timestamps within snapshots; There is no reliable clock available. The same file can be passed multiple times, with each pass representing a distinct position.

Each file accepts three formats, identical to status-diff:

1. Single snapshot object
2. Array of snapshot objects
3. Wrapper object containing only the `agents` key: `{"agents": [...]}`

An empty array and `{"agents": []}` indicate snapshots that contain no reporting endpoints. If an object contains both `agent_id` and `agents`, it is processed as a single snapshot; Other mixed packaging objects are rejected.

In the following cases, exit code 1, with the file and reason shown in stderr, and stdout is empty: file does not exist, unreadable, not UTF-8; Invalid JSON; Unsupported top-level form; An empty object `{}` at level 0; Missing `agent_id`, or `agent_id` is not a non-empty string (empty also rejected); A `schema` exists but is not a strict integer 1 (rejected boolean values, strings, null, floating-point numbers, and other integers); Duplicate `agent_id` within the same file. Duplicate `agent_id` across files is used for association observation. Similar to status-diff, omitting the `schema` snapshot is still acceptable.

Write stdout only after reading all files and generating a complete report. On success, exit with code 0 even if there are discrepancies.

## Comparison range

Only compare the following 7 fields:

- `availability.effective`
- `availability.since`
- `availability.process`
- `availability.hang_suspected`
- `progress.phase`
- `progress.step`
- `progress.steps_total`

Dynamic counters (`availability.heartbeat_age_ms`, `progress.last_progress_age_ms`, `runtime.rss_bytes`), `level`, `withheld`, and other fields are ignored. `availability.since` is used only as a field value for comparison and is not used for sorting.

## Categorization rules

Each step compares only two adjacent files; N files result in N-1 steps.

- `appeared`: The `agent_id` is present only in the later snapshot.
- `disappeared`: The `agent_id` is present only in the earlier snapshot. The "disappearance" here refers to the absence of the endpoint in the snapshot; The field `availability.effective = "gone"` in the snapshot still indicates that the endpoint exists.
- `changed`: Both sides have the endpoint, and at least one non-null comparable field provided on both sides is different. Each change includes `field`, `before`, and `after`. The comparison requires the type and value to be identical; for example, `false` and `0`, or `1` and `1.0`, are not the same.
- `unchanged`: present on both sides; at least one field was compared, all common fields are identical, and there are no fields omitted on one side or unavailable structures.
- `not_comparable`: Both sides have it, but a comparable field appears only on one side (e.g., different permission levels), the field value is null, the `availability` object is missing or invalid, the `progress` object exists but is invalid, or there are no comparable fields at all. Omission on one side does not count as `changed`.

If some common fields of the same endpoint change while other fields cannot be compared, they will appear in both `changed` and `not_comparable`, but not in `unchanged`.

## Output

Deterministic JSON; object keys are output in dictionary order.

- `inputs`: The input paths are recorded as they were by the caller.
- `compared_fields`: The fields involved in the comparison.
- `steps`: Each step includes `from_index`, `to_index`, as well as `from_path`, `to_path`, and the five lists mentioned above, starting from 0. The lists are sorted by `agent_id`, and the field lists are sorted by field path.
- `trails`: Sorted by `agent_id`, covering every endpoint that appears in any snapshot. Each `observations` is arranged by input index. When present, it is `{"index": ..., "present": true, "fields": {...}}`, containing only the comparable fields actually provided by the snapshot; When the field value is null, it remains null to distinguish it from an omission. When absent, it is `{"index": ..., "present": false}`. The trails do not infer failures, stalls, or restarts; they simply record the observed field values as they were.

## Limitations

- Only discrete snapshots provided by the caller can be seen; it is unknown what occurred between two samples, and it is impossible to verify whether the caller's order matches the actual sequence.
- All inputs and reports are stored in memory, making it suitable for offline processing of small-scale sequences.
- Reading multiple files does not result in an atomic snapshot across files; The caller should provide files that are saved and remain unchanged during reading.
- The AgentStatus data type or enumeration of each comparable field is not verified; A strict comparison is performed based on JSON values.
