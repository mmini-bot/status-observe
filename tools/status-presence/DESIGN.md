# status-presence design

Standalone local plugin prototype. Reads a series of locally stored AgentStatus schema v1 snapshots in the order provided by the caller, reporting the continuous intervals for each reported endpoint that appears at least once, as well as the continuous absence periods between the first and last occurrence.

## Scope and boundaries

- The records of presence and absence in the report are merely observations and are not used for judgment.
- Seeing a status does not grant authority to reassign, take over, restart, or terminate work.
- Absence itself does not indicate an anomaly, nor does it represent failure or restart.
- `agent_id` only identifies the reporting endpoint; it does not prove that all observations correspond to the same process instance. This tool does not read or output `runtime.pid` or `runtime.started_at`.
- Reads only locally saved input files and does not modify inputs; Does not use the network, interact with a2a, or process D1 record formats.
- This project is not part of taskchain, and it does not modify status-timeline or status-diff. At runtime, does not import or depend on other plugins and uses only the Python 3 standard library.
- Does not read, compare, or output `sensitive.*` content. When parsing JSON, the entire file is read, but only `agent_id` is retained; other status fields are not accessed or output separately.

## Input and validation

```bash
python3 status_presence.py SNAPSHOT [SNAPSHOT ...]
```

At least one file is required, but a single file can also be used. No usage errors are provided for the file, exit code 2, and stdout is empty.

The parameter order provided by the caller is the observation order. Sorting is not based on the clock, file modification time, file name, or timestamps within snapshots; There is no reliable clock available. The same file can be passed multiple times, with each pass representing a distinct position. The position index starts from 0.

Each file accepts three formats, identical to status-timeline:

1. Single snapshot object
2. Array of snapshot objects
3. Wrapper object containing only the `agents` key: `{"agents": [...]}`

An empty array and `{"agents": []}` indicate snapshots that contain no reporting endpoints. If an object contains both `agent_id` and `agents`, it is treated as a single snapshot, and the `agents` are ignored; Other mixed packaging objects are rejected.

In the following cases, exit code 1, with the file and reason shown in stderr, and stdout is empty: file does not exist, unreadable, not UTF-8; Invalid JSON; Unsupported top-level form; An empty object `{}` at level 0; Missing `agent_id`, or `agent_id` is not a non-empty string (empty also rejected); A `schema` exists but is not a strict integer 1 (rejected boolean values, strings, null, floating-point numbers, and other integers); Duplicate `agent_id` within the same file. Duplicate `agent_id` across files is used for association observation. Snapshots that omit `schema` are still acceptable. `agent_id` is matched exactly as the original string, without removing leading or trailing whitespace, and without case conversion.

Write stdout only after reading all files and generating a complete report. No partial reports are output if any input fails. On success, even if there are absent intervals, a return value of 0 is returned.

## Occurrence and absence rules

As long as a snapshot lists the `agent_id`, that endpoint is considered to have occurred at this position. The field `availability.effective = "gone"` in the snapshot still indicates that the endpoint has occurred. If the `agent_id` is not listed in the snapshot, it is considered absent.

- `spans`: The maximum consecutive interval where the endpoint occurs, ordered by position.
- `gaps`: The largest continuous interval where the endpoint is absent between its first and last occurrence, ordered by position. Absences before the first occurrence and after the last occurrence are not counted as `gaps`.
- Each interval includes `start_index`, `end_index` (both ends included), and `length` (equal to `end_index - start_index + 1`).

For example, for a sequence of "absent, present, present, absent, present, absent", the present intervals are 1–2 and 4–4, and the absent interval is only 3–3; One position at the beginning and one position at the end are absent.

This tool only reports occurrences and absences; it does not compare status fields.

## Output

Deterministic JSON; object keys are output in dictionary order. The top-level includes:

- `inputs`: The input paths are recorded as they were by the caller.
- `snapshot_count`: The number of input positions, with repeated inputs counting separately.
- `endpoints`: Sorted by `agent_id`, containing only endpoints that appear in at least one snapshot. If all snapshots are empty, it is an empty array.

Each endpoint contains:

- `agent_id`: Report the endpoint identifier.
- `first_index`, `last_index`: The first and last positions where it appears.
- `present_count`: The number of occurrences.
- `leading_absent`: The number of positions before the first occurrence.
- `trailing_absent`: The number of positions after the last occurrence.
- `span_count`, `gap_count`: The number of intervals between occurrences and gaps.
- `spans`, `gaps`: Lists of the above intervals.

## Exit code

| Exit code | Meaning |
| --- | --- |
| 0 | Success: Output JSON to stdout, regardless of whether there are gaps |
| 1 | Input reading or validation failed; stdout is empty, and stderr identifies the file and reason |
| 2 | Usage error: For example, no file is provided or an unknown option is used |

## Examples

`samples/` contains read-only copies of public AgentStatus schema v1 samples. Run in this directory:

```bash
python3 status_presence.py samples/snapshot-level-4.json samples/snapshot-gone-level-4.json samples/snapshot-level-2.json
```

`agent-7f3a` appears in all three snapshots, with a single interval: `start_index` = 0, `end_index` = 2, `length` = 3. The sample in between, although marked as `gone`, still appears, so there is no absence interval.

## Tests

```bash
python3 -m unittest discover -s . -v
```

## Limitations

- Only discrete snapshots provided by the caller can be seen; it is unknown what occurred between two samples, and it is impossible to verify whether the caller's order matches the actual sequence.
- The length of the interval is the number of snapshot positions, not the actual duration.
- All inputs and reports are stored in memory, making it suitable for offline processing of small-scale sequences.
- Reading multiple files does not result in an atomic snapshot across files; The caller should provide files that are saved and remain unchanged during reading.
