# status-observe design

This is a merged entry point created according to the mapping table confirmed by Mark; it is not a new algorithm.

## Boundaries

- Only dispatches commands: maps subcommand names to the original plugin scripts in tools/, forwards arguments unchanged, and returns exit codes unchanged.
- Does not change the original plugins' input validation, output, or read-only stance.
- Does not import other combined plugins, use the network, or connect to a2a.
- Does not delete the original 100 plugin directories.

## Mapping

No corresponding item in the overall roadmap (AgentStatus snapshot observation; not force-mapped)

Number of members: 24. See mapping.json and README.md for the list.
