# status-visibility

The read-only report locally saved one or more AgentStatus schema v1 snapshots actually exposes which comparable fields. Depends only on the Python 3 standard library.

## Approach

- Visibility is merely an observation; it does not determine whether fields are incorrectly hidden.
- Being visible does not mean having the authority to reassign, take over, restart, or terminate work.
- `agent_id` only identifies the reported endpoint and is not a process instance; Neither `runtime.pid` nor `runtime.started_at` are read or output.
- No `sensitive.*` content is read, compared, or outputted, nor are the specific values of status fields displayed.
- It is not part of taskchain, does not import other plugins, does not use networking or a2a, and does not process D1 record formats.

## Usage

```bash
python3 status_visibility.py SNAPSHOT [SNAPSHOT ...]
```

At least one file is required. The parameter order is the unique order; no sorting by clock time is performed. It accepts a single snapshot object, an array of snapshot objects, or `{"agents": [...]}`.

| Exit code | Meaning |
| --- | --- |
| 0 | Success, deterministic JSON output to stdout |
| 1 | Input reading or validation failed; stdout is empty, and stderr identifies the file and reason |
| 2 | Usage error, such as missing file or unknown option |

## Examples

`samples/` contains read-only copies of public AgentStatus schema v1 samples. Run in this directory:

```bash
python3 status_visibility.py samples/snapshot-level-1.json samples/snapshot-level-4.json samples/snapshot-gone-level-4.json
```

## Tests

```bash
python3 -m unittest discover -s . -v
```

See DESIGN.md for details.
