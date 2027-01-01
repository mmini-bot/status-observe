# status-visibility design

Standalone local plugin prototype. Reads one or more locally stored snapshots of the AgentStatus schema v1 in the order provided by the caller, reports only the comparable fields actually exposed by each reporting endpoint at each input position, the declared `level`, and the `withheld` list after filtering sensitive items, and summarizes the number of field exposures at each endpoint at the occurrence position.

## Scope and boundaries

- Field visibility in the report is merely an observation; it does not determine whether a field should be hidden or if there is an exception in permissions.
- Seeing a certain state or field does not mean that there is authority to reassign, take over, restart, or terminate work.
- `agent_id` only identifies the reporting endpoint; it does not prove that all observations correspond to the same process instance. This tool does not read, compare, output `runtime.pid` or `runtime.started_at`.
- Reads only locally saved input files and does not modify inputs; Does not use the network, interact with a2a, or process D1 record formats.
- This project is not part of taskchain; it does not import or depend on other plugins, and only uses the Python 3 standard library.
- It does not read, compare, or output any `sensitive.*` content, nor do it output the specific values of any state field.

## Input and validation

```bash
python3 status_visibility.py SNAPSHOT [SNAPSHOT ...]
```

At least one file is required, but a single file can also be used. If a file is provided or an unknown option is used, it results in a usage error, exit code 2, and empty stdout.

The parameter order provided by the caller is the only order. Sorting is not based on the clock, file modification time, file name, or timestamps within snapshots; There is no reliable clock available. The same file can be passed multiple times; each pass is a separate position, with indexing starting from 0.

Each file accepts three formats, identical to `status-presence`:

1. Single snapshot object
2. Array of snapshot objects
3. Wrapper object containing only the `agents` key: `{"agents": [...]}`

An empty array and `{"agents": []}` indicate snapshots that contain no reporting endpoints. If an object contains both `agent_id` and `agents`, it is treated as a single snapshot, and the `agents` are ignored; Other mixed packaging objects are rejected.

In the following cases, exit code 1, with the file and reason shown in stderr, and stdout is empty: file does not exist, unreadable, not UTF-8; Invalid JSON; Unsupported top-level form; An empty object `{}` at level 0; Missing `agent_id`, or `agent_id` is not a non-empty string (empty also rejected); A `schema` exists but is not a strict integer 1 (rejected boolean values, strings, null, floating-point numbers, and other integers); Duplicate `agent_id` within the same file. Snapshots that omit `schema` are still acceptable. `agent_id` is matched exactly as the original string.

The entire input is validated, and a complete report is generated before stdout is written. No partial reports are output if any input fails.

## Visibility rules

For each reported endpoint in each input position, report the following content:

- `agent_id`: Report the endpoint identifier.
- `level`: Output exactly as the string when the top level of the snapshot is `"level"`; Otherwise, output `null`. The permission level is not inferred based on missing fields.
- `fields`: The following seven comparable fields are marked as `"present"` or `"omitted"`:
  - `availability.effective`
  - `availability.since`
  - `availability.process`
  - `availability.hang_suspected`
  - `progress.phase`
  - `progress.step`
  - `progress.steps_total`
  A nested object is considered `"present"` as long as it exists and contains the corresponding key (even if the key value is `null`, `false`, or `0`), and no field value is output.
- `withheld`: When the top level of the snapshot is `"withheld"` and it is an array, only entries that are strings, do not start with `"sensitive"`, and do not contain `"sensitive."` are retained; Otherwise, an empty array `[]`. Never read, compare, or output `sensitive.*` content.

Aggregate across positions (`endpoints`), sorted by `agent_id`:

- `agent_id`: Report the endpoint identifier.
- `positions`: A list of input position indices where this endpoint appears, in the order of callers.
- `observation_count`: Number of occurrences.
- `fields`: For the above seven fields, count the number of `present` and `omitted` values at each occurrence position.

## Output and exit code

Output deterministic JSON (object keys sorted lexicographically), with top-level keys including `inputs`, `snapshot_count`, `snapshots`, and `endpoints`.

| Exit code | Meaning |
| --- | --- |
| 0 | Success, output JSON to stdout. |
| 1 | Input reading or validation failed; stdout is empty, and stderr identifies the file and reason |
| 2 | Usage error: For example, no file is provided or an unknown option is used |

## Limitations

- Can only observe local discrete snapshots provided by the caller; does not verify whether the caller's order matches the actual sequence.
- The existence of a field merely indicates that this key appears in a snapshot, without judging whether the value is valid or the latest.
- All inputs and reports are stored in memory, suitable for offline processing of small-scale snapshot sequences.
