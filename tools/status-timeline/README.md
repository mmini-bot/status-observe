# status-timeline

A series of locally stored AgentStatus (schema v1) snapshots are read in the order of the caller, outputting observations between adjacent snapshots and the trajectory for each `agent_id`. For detailed rules, see [DESIGN.md](./DESIGN.md). This directory can be published independently.

## Scope and boundaries

- The differences reported are merely observations and not judgments.
- Seeing a status does not grant authority to reassign, take over, restart, or terminate work.
- The difference itself is not an anomaly, nor does it indicate failure.
- `agent_id` only identifies the reporting endpoint; it does not prove that all observations correspond to the same process instance. This tool does not read or output `runtime.pid` or `runtime.started_at`.
- Reads only locally saved input files and does not modify inputs; Does not use the network, interact with a2a, or process D1 record formats.
- This project is not part of taskchain, and it does not modify status-diff. At runtime, does not import or depend on other plugins and uses only the Python 3 standard library.
- Does not read, compare, or output `sensitive.*` content.

## Use

```bash
python3 status_timeline.py SNAPSHOT [SNAPSHOT ...]
```

At least two files are required. Each file can be a single snapshot object, an array of snapshot objects, or `{"agents": [...]}`. The order is entirely determined by the parameter order and is not sorted based on timestamps.

Only `availability.effective`, `availability.since`, `availability.process`, `availability.hang_suspected`, `progress.phase`, `progress.step`, and `progress.steps_total` are compared.

The output JSON includes:

- `inputs`: Ordered input paths.
- `steps`: `appeared`, `disappeared`, `changed`, `unchanged`, and `not_comparable` between adjacent files. Fields omitted on one side due to permission differences are classified as `not_comparable`.
- `trails`: Whether each `agent_id` appears at each input position, along with the comparable field values provided at that time.

| Exit code | Meaning |
| --- | --- |
| 0 | Success: stdout outputs JSON, regardless of whether there are differences |
| 1 | Input reading or validation failed; stdout is empty, and stderr identifies the file and reason |
| 2 | Usage error, for example when there are fewer than two files |

## Examples

`samples/` contains read-only copies of public AgentStatus schema v1 samples. Run in this directory:

```bash
python3 status_timeline.py samples/snapshot-level-4.json samples/snapshot-gone-level-4.json samples/snapshot-level-2.json
```

Output two steps: In step one, `availability.effective` of `agent-7f3a` changes from `busy` to `gone`, and `availability.process` changes from `running` to `gone`; In step two, both fields return to `busy` and `running`. This endpoint exists in three snapshots; there are three observations of the trajectory, so sensitive fields are not output.

## Tests

```bash
python3 -m unittest discover -s . -v
```
