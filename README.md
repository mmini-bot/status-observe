# status-observe

Read-only observations of the agentstatus surface (snapshots, presence, progress).

Status: early.

These tools observe AgentStatus snapshots. This package merges 24 previously independent plugins. The code, design notes, and tests of each original plugin are kept under `tools/<original-plugin-name>/`, with behavior unchanged. The original plugin directories used for the merge were neither deleted nor modified.

Corresponding milestone: No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped)

Requires Python 3 and only the standard library.

## Usage

Run from the repository root:

```bash
python3 status_observe.py list
python3 status_observe.py <original-plugin-name> [original arguments ...]
python3 status_observe.py status-diff --help
python3 status_observe.py status-diff earlier.json later.json
```

The same plugin can be run directly from its own directory:

```bash
cd tools/status-diff
python3 status_diff.py --help
```

## Tests

Tests are run separately in each plugin directory because the plugins are independent. Run the following from the repository root to run all 24 test suites:

```bash
python3 -B - <<'PY'
import subprocess, sys
from pathlib import Path

failed = False
for d in sorted(Path("tools").iterdir()):
    if d.is_dir():
        print(f"== {d.name} ==", flush=True)
        result = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "discover", "-s", ".", "-v"],
            cwd=d,
        )
        failed = failed or result.returncode != 0
sys.exit(1 if failed else 0)
PY
```

To run one plugin's tests:

```bash
python3 -B -m unittest discover -s tools/status-diff -v
```
## Documentation

- [Plugins](docs/PLUGINS.md): original plugin names, descriptions, and arguments.
- [DESIGN.md](DESIGN.md): dispatcher design and boundaries.
- [mapping.json](mapping.json): mapping from original plugin numbers and names to this package.

This repository is part of the Tongqi open-source plugin suite, following the a2a and agentstatus projects. The original plugin names stay stable.

## License

Apache-2.0 (see [LICENSE](LICENSE)).

## Included original plugins

| No. | Original plugin | Milestone |
| --- | --- | --- |
| 5 | [status-diff](tools/status-diff/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 6 | [status-timeline](tools/status-timeline/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 7 | [status-presence](tools/status-presence/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 8 | [status-visibility](tools/status-visibility/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 17 | [status-coappear](tools/status-coappear/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 21 | [status-level-track](tools/status-level-track/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 27 | [status-availability-track](tools/status-availability-track/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 37 | [status-roster](tools/status-roster/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 45 | [status-everywhere](tools/status-everywhere/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 46 | [status-once](tools/status-once/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 47 | [status-progress-track](tools/status-progress-track/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 55 | [status-count](tools/status-count/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 56 | [status-level-groups](tools/status-level-groups/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 57 | [status-phase-groups](tools/status-phase-groups/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 73 | [status-availability-groups](tools/status-availability-groups/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 74 | [status-process-groups](tools/status-process-groups/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 75 | [status-sequence](tools/status-sequence/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 76 | [status-stable](tools/status-stable/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 77 | [status-hang](tools/status-hang/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 79 | [status-step-groups](tools/status-step-groups/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 96 | [status-step-track](tools/status-step-track/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 97 | [status-process-track](tools/status-process-track/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 98 | [status-steps-total-groups](tools/status-steps-total-groups/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
| 99 | [status-withheld](tools/status-withheld/README.md) | No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped) |
