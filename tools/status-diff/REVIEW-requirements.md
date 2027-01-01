# Requirements and scope review (REVIEW-requirements.md)

Role records:
- **Temporary Product Manager role**: Verify scope boundaries, isolation from D1 and existing plugins, and clear acceptance criteria.
- **Temporary development role**: Implement `status_diff.py` and `test_status_diff.py` according to acceptance criteria, and complete documentation and testing verification.

---

## 1. Scope independence check

### 1.1 Fully independent from D1 (`taskchain`)
- D1 is managed by the Butler Agent, covering record specifications, canonical encoding, binding format, TCB1 packaging, signing, verifier, and D2 fixtures.
- `status-diff` **does not parse, generate, or depend on** any D1 record format or taskchain file; it only performs read-only comparison of locally saved AgentStatus schema v1 state snapshots JSON.

### 1.2 No overlap with existing independent plugins
- `identity-map`: Comparison between identity mapping and the roster.
- `record-copies`: Access to SHA-256 copies of a single local directory, export of inventory, and health check.
- `copy-bundle`: Local directory packaging, verification, and import of opaque byte copies.
- `agentstatus` / `a2a`: State collection endpoint and message communication protocol.
- `status-diff` (this project): Generates an offline, read-only difference report for two finalized AgentStatus snapshot files. No changes or import of any of the above project code.

### 1.3 Principle Red Line (aligned with Tongqi blueprint)
- Seeing a status change **does not mean** that you have the authority to reassign.
- The status difference itself **does not mean** that it is necessary to report Mark’s anomalies or duty failure.
- The same `agent_id` only indicates the same reporting endpoint identifier, **and does not prove** that both refer to the same running process instance.
- Never output or transmit the content of the `sensitive.*` field.

---

## 2. Acceptance Criteria

1. **CLI interface**: `python3 status_diff.py <earlier.json> <later.json>`; Incorrect parameter usage retains the `argparse` default exit code `2`.
2. **Input Format**: Each input file supports three JSON formats:
   - A single snapshot object `{...}`
   - A snapshot array `[{...}, ...]`
   - An object wrapper `{"agents": [{...}, ...]}`
   All other top-level formats are rejected.
3. **Matching Rule**: Matching is performed only based on `agent_id`.
4. **Output Report**: stdout outputs structured JSON with all lists sorted in a definite order, including:
   - `appeared` (after but before)
   - `disappeared` (before but after)
   - `changed` (both sides present and at least one comparable non-fluctuant field differs, listing `field`, `before`, `after`)
   - `unchanged` (fields present on both sides and comparable, no missing or non-comparable fields)
   - `not_comparable` (fields present on both sides but with unilateral omitted fields or unavailable snapshots;**never treat unilateral omitted fields as changes**); **Never consider unilateral omitted fields as changes**
5. **Comparable field whitelist**: Only compare `availability.effective`, `availability.since`, `availability.process`, `availability.hang_suspected`, `progress.phase`, `progress.step`, and `progress.steps_total`. Ignore volatile counters (`heartbeat_age_ms`, `last_progress_age_ms`, `rss_bytes`, etc.) and other fields. **Never reveal `sensitive.*`**.
6. **Fail-Closed**: Empty object `{}` at Level 0, missing or invalid `agent_id`, `schema` present but not an integer `1`, duplicate `agent_id` within a single file, invalid JSON or unreadable file all result in exit code `1` and failure, with empty stdout and reasons output to stderr.
7. **Success exit code**: Always exit code `0` for successful comparisons (even if there are differences).
8. **Read-only and no network**: No modification of input files, no network requests, relying solely on Python 3 standard library.
9. **Test coverage**: Use `unittest` to cover identical snapshots, `effective` changes, additions/removals, arrays matching `{"agents": [...]}`, low-privilege omission of `progress` field treated as `not_comparable` instead of `changed`, only variable fields differing treated as `unchanged`, no leakage of sensitive fields, duplicate `agent_id`, `schema` != 1, empty object `{}`, invalid JSON, no change in input file bytes after execution, and public golden fixture sample validation.

---

## 3. Role handover and verification records

- **Product manager review conclusion**: Passed. The scope is clean, can be independently open-sourced, has zero coupling with D1 and existing plugins, and has clear boundaries.
- **Development implementation and self-testing**: `status_diff.py`, `test_status_diff.py`, `DESIGN.md`, and `README.md` have been implemented according to the 9 acceptance criteria mentioned above, along with a publicly accessible read-only AgentStatus schema v1 golden sample (`samples/`).
