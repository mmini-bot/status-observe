# status-presence

Read a series of locally saved AgentStatus (schema v1) snapshots in the order of the caller, and output the intervals where each `agent_id` appears consecutively, as well as the consecutive absence intervals in between. For detailed rules, see [DESIGN.md](./DESIGN.md). This directory can be published independently.

## Scope and boundaries

- The records of presence and absence in the report are merely observations and are not used for judgment.
- Seeing a status does not grant authority to reassign, take over, restart, or terminate work.
- Absence itself does not indicate an anomaly, nor does it represent failure or restart.
- `agent_id` only identifies the reporting endpoint; it does not prove that all observations correspond to the same process instance. This tool does not read or output `runtime.pid` or `runtime.started_at`.
- Reads only locally saved input files and does not modify inputs; Does not use the network, interact with a2a, or process D1 record formats.
- This project is not part of taskchain, and it does not modify status-timeline or status-diff. At runtime, does not import or depend on other plugins and uses only the Python 3 standard library.
- Does not read, compare, or output `sensitive.*` content. When parsing JSON, the entire file is read, but only `agent_id` is retained; other status fields are not accessed or output separately.

## Use

```bash
python3 status_presence.py SNAPSHOT [SNAPSHOT ...]
```

At least one file is required, but a single file can also be used. Each file can be a single snapshot object, an array of snapshot objects, or `{"agents": [...]}`. The order is entirely determined by the parameter order and is not sorted based on timestamps. The same file can be passed repeatedly; each time is a separate position.

The snapshot lists the `agent_id` even when absent, as long as `availability.effective = "gone"`. Only report occurrences and absences; do not compare status fields.

The output JSON includes:

- `inputs`: Ordered input paths.
- `snapshot_count`: number of input positions.
- `endpoints`: sorted by `agent_id`. Each endpoint includes the first and last occurrence positions, frequency, the number of absences at the start and end, as well as `spans` (consecutive occurrence intervals) and `gaps` (consecutive absence intervals between the first and last occurrence). The index starts from 0, and both ends are included. Absences at the start and end are not counted as `gaps`.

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

`agent-7f3a` appears 3 times, with a single consecutive interval from position 0 to 2 (length 3), without any absent intervals. The second sample is marked as `gone`, but the endpoint still counts as appearing.

If an empty snapshot is created in this directory and placed in a temporary file, the intermediate absences can be observed:

```bash
tmp=$(mktemp)
printf '[]\n' > "$tmp"
python3 status_presence.py samples/snapshot-level-4.json "$tmp" samples/snapshot-level-2.json
rm "$tmp"
```

At this point, `agent-7f3a` has two appearance intervals (position 0 and position 2), and one absence interval (position 1).

## Tests

```bash
python3 -m unittest discover -s . -v
```
