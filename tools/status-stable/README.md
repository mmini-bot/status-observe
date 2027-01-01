# status-stable

The read-only check determines whether seven comparable fields between multiple appearances remain unchanged for each endpoint, categorizing them into stable, changing, and insufficiently observed groups. Depends only on the Python 3 standard library. See [DESIGN.md](DESIGN.md) for details.

## Approach

- Read-only observation: does not modify, repair, import, or delete inputs.
- Does not parse record contents or output blob bytes; The file-byte SHA-256 is not a D1 record digest.
- The results are only observations; they do not determine anomalies or grant permission to reassign, take over, restart, or terminate work.
- Does not import other plugins, use the network or a2a, and is not part of taskchain.

## Usage

```bash
python3 status_stable.py SNAPSHOT [SNAPSHOT ...]
```

| Exit code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Any input is unreadable or fails validation; stdout is empty |
| 2 | Usage error |

## Tests

```bash
python3 -B -m unittest discover -s . -v
```
