# status-diff

A tool for read-only comparison of two locally saved AgentStatus (schema v1) snapshot states. Relies solely on the Python 3 standard library, has no network access, does not modify input files, and does not depend on `taskchain`, `copy-bundle`, `record-copies`, `identity-map`, `a2a`, or `agentstatus` code.

Detailed design, boundaries, and non-goals can be found in [DESIGN.md](./DESIGN.md); requirement verification and acceptance criteria are detailed in [REVIEW-requirements.md](./REVIEW-requirements.md).

## Important statement (what this tool does not do)

- **Read-only observation, no judgment**: This tool only objectively lists the field differences between the two snapshots.
- **Seeing the status does not mean authority to reassign**: The `changed`, `disappeared`, or `not_comparable` values in the output do not constitute authorization for reassigning, taking over, or restarting.
- **A difference is not an anomaly**: a status change does not by itself represent an anomaly that must be reported to Mark, nor does it mean that any agent failed in its duty.
- **The same `agent_id` does not prove the same process instance**: Aligning by `agent_id` only indicates that the reported endpoint ID is the same.
- **Do not disclose sensitive fields**: Any content within `sensitive.*` will never appear in the output report.

## Usage instructions

```bash
python3 status_diff.py <earlier.json> <later.json>
```

### Supported input JSON formats

Each file can be either of the following:

1. A single snapshot object: `{"schema": 1, "agent_id": "agent-7f3a", ...}`
2. An array of snapshot objects: `[{...}, {...}]`
3. A wrapping object: `{"agents": [{...}, {...}]}`

### Exit code

- `0`: Comparison successful (regardless of whether differences exist), stdout outputs a JSON report.
- `1`: Input validation or reading failed (such as an empty object `{}`, missing `agent_id`, `schema != 1`, duplicate `agent_id` within the file, invalid JSON, etc.), stdout is empty, and the reason is output to stderr.
- `2`: Incorrect usage of command line arguments (`argparse` default behavior).

### Comparison fields

Only the following 7 non-fluctuant fields are compared:
- `availability.effective`
- `availability.since`
- `availability.process`
- `availability.hang_suspected`
- `progress.phase`
- `progress.step`
- `progress.steps_total`

Automatically ignore mutable counters such as `availability.heartbeat_age_ms`, `progress.last_progress_age_ms`, and `runtime.rss_bytes`; Comparable fields that are omitted on one side (e.g., snapshots at different permission levels) are recorded under `not_comparable` instead of `changed`.

## Example (using the public golden fixtures in `samples/`);

The `samples/` directory contains golden snapshot samples of schema v1 read-only from the public store `mmini-bot/agentstatus` (`testdata/schema-v1/`):

```bash
# Comparisons between different permission levels (level 1 presence vs level 2 progress) -> Omitted fields are classified as `not_comparable`;
python3 status_diff.py samples/snapshot-level-1.json samples/snapshot-level-2.json

# Comparisons of status changes (level 4 busy vs level 4 gone) -> `changed` only lists valid state and process changes, never revealing `sensitive.*`;
python3 status_diff.py samples/snapshot-level-4.json samples/snapshot-gone-level-4.json
```

## Run tests

```bash
python3 -m unittest discover -s . -v
```
