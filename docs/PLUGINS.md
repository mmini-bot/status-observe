# Plugins

This package contains 24 previously independent plugins. The original plugin names stay stable.

Run from the repository root:

```bash
python3 status_observe.py list
python3 status_observe.py <original-plugin-name> [original arguments ...]
python3 status_observe.py <original-plugin-name> --help
```

Each plugin can also be run directly, for example:

```bash
cd tools/status-diff && python3 status_diff.py --help
```

SNAPSHOT is a locally saved AgentStatus snapshot file. Snapshots are processed in the order supplied by the caller. Square brackets denote optional arguments.

All plugins below are read-only. Every plugin also accepts -h or --help.

| No. | Original plugin | What it does | Arguments |
| --- | --- | --- | --- |
| 5 | [status-diff](../tools/status-diff/README.md) | Compares two locally saved AgentStatus (schema v1) snapshots without making operational judgments. | `earlier later` |
| 6 | [status-timeline](../tools/status-timeline/README.md) | Reports observed differences between adjacent snapshots and the trajectory of each agent_id, in caller order. | `SNAPSHOT SNAPSHOT [SNAPSHOT ...]` |
| 7 | [status-presence](../tools/status-presence/README.md) | Reports continuous intervals of presence and intervening intervals of absence for each agent_id, in caller order. | `SNAPSHOT [SNAPSHOT ...]` |
| 8 | [status-visibility](../tools/status-visibility/README.md) | Reports which comparable fields are actually exposed by locally saved AgentStatus schema v1 snapshots. | `SNAPSHOT [SNAPSHOT ...]` |
| 17 | [status-coappear](../tools/status-coappear/README.md) | Reports endpoints in each snapshot, unordered pairs of endpoints that appear together, and endpoints that never appear with another endpoint. | `SNAPSHOT [SNAPSHOT ...]` |
| 21 | [status-level-track](../tools/status-level-track/README.md) | Tracks the declared top-level level of each endpoint at every occurrence and reports changes, in caller order. | `SNAPSHOT [SNAPSHOT ...]` |
| 27 | [status-availability-track](../tools/status-availability-track/README.md) | Tracks the declared availability.effective of each endpoint at every occurrence and reports changes, in caller order. | `SNAPSHOT [SNAPSHOT ...]` |
| 37 | [status-roster](../tools/status-roster/README.md) | Lists endpoint IDs per snapshot and the positions and counts of each endpoint, without outputting status values or sensitive fields. | `SNAPSHOT [SNAPSHOT ...]` |
| 45 | [status-everywhere](../tools/status-everywhere/README.md) | Lists endpoints appearing in every status snapshot and endpoints appearing in only some snapshots. | `SNAPSHOT [SNAPSHOT ...]` |
| 46 | [status-once](../tools/status-once/README.md) | Lists endpoints appearing in only one snapshot position with their indexes and paths, and summarizes repeatedly occurring endpoints. | `SNAPSHOT [SNAPSHOT ...]` |
| 47 | [status-progress-track](../tools/status-progress-track/README.md) | Tracks progress.phase for each endpoint in caller order and records changed, unchanged, and unknown steps. | `SNAPSHOT [SNAPSHOT ...]` |
| 55 | [status-count](../tools/status-count/README.md) | Counts endpoints in each AgentStatus snapshot in caller order and provides a total. | `SNAPSHOT [SNAPSHOT ...]` |
| 56 | [status-level-groups](../tools/status-level-groups/README.md) | Groups endpoints within each AgentStatus snapshot by their declared top-level level. | `SNAPSHOT [SNAPSHOT ...]` |
| 57 | [status-phase-groups](../tools/status-phase-groups/README.md) | Groups endpoints within each AgentStatus snapshot by progress.phase. | `SNAPSHOT [SNAPSHOT ...]` |
| 73 | [status-availability-groups](../tools/status-availability-groups/README.md) | Groups endpoints within each AgentStatus snapshot by availability.effective. | `SNAPSHOT [SNAPSHOT ...]` |
| 74 | [status-process-groups](../tools/status-process-groups/README.md) | Groups endpoints within each AgentStatus snapshot by availability.process. | `SNAPSHOT [SNAPSHOT ...]` |
| 75 | [status-sequence](../tools/status-sequence/README.md) | Compares adjacent AgentStatus snapshots in caller order and lists retained, appearing, and disappearing endpoints. | `SNAPSHOT SNAPSHOT [SNAPSHOT ...]` |
| 76 | [status-stable](../tools/status-stable/README.md) | Classifies endpoints as stable, changed, or insufficiently observed based on seven comparable fields across occurrences. | `SNAPSHOT [SNAPSHOT ...]` |
| 77 | [status-hang](../tools/status-hang/README.md) | Lists endpoints per snapshot whose availability.hang_suspected is true, false, or missing or non-boolean, with aggregate counts. | `SNAPSHOT [SNAPSHOT ...]` |
| 79 | [status-step-groups](../tools/status-step-groups/README.md) | Groups endpoints within each AgentStatus snapshot by integer progress.step. | `SNAPSHOT [SNAPSHOT ...]` |
| 96 | [status-step-track](../tools/status-step-track/README.md) | Tracks integer progress.step for each endpoint in caller order and records changed, unchanged, and unknown observations. | `SNAPSHOT [SNAPSHOT ...]` |
| 97 | [status-process-track](../tools/status-process-track/README.md) | Tracks each endpoint's declared availability.process values and changes, in caller order. | `SNAPSHOT [SNAPSHOT ...]` |
| 98 | [status-steps-total-groups](../tools/status-steps-total-groups/README.md) | Groups endpoints within each AgentStatus snapshot by integer progress.steps_total, with a separate unknown group. | `SNAPSHOT [SNAPSHOT ...]` |
| 99 | [status-withheld](../tools/status-withheld/README.md) | Lists filtered top-level withheld entries per endpoint, groups identical lists, and counts empty lists. | `SNAPSHOT [SNAPSHOT ...]` |
