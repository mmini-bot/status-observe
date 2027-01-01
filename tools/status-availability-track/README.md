# status-availability-track

It reads and tracks the availability.effective declaration and its changes for each occurrence of an AgentStatus reported endpoint in the order of the caller. Depends only on the Python 3 standard library. See [DESIGN.md](DESIGN.md) for details.

## Approach

- Read-only observation: does not modify, repair, import, or delete inputs.
- Availability changes are merely observations; no anomalies are determined, nor is any permission to reassign tasks granted.
- Do not output availability.since, sensitive.*, runtime.pid, or runtime.started_at.
- Does not import other plugins, use the network or a2a, and is not part of taskchain.

## Usage

```bash
python3 status_availability_track.py SNAPSHOT [SNAPSHOT ...]
```

| Exit code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Any input is unreadable or fails validation; stdout is empty |
| 2 | Usage error |

## Tests

```bash
python3 -m unittest discover -s . -v
```
