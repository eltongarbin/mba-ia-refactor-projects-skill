# Audit report template

Use this template for Phase 2 output. Cite line numbers as they appear in the audited revision. Do not include secret values, personal data, or exploit payloads.

```markdown
# Architecture Audit — <project>

- Audit status: Phase 2 complete; no application files modified
- Revision/branch: <commit or branch if known>
- Scope: <files/directories inspected>
- Stack: <language, framework, declared versions, persistence>
- Domain: <one sentence>
- Files examined: <count/list or reproducible inventory>
- Test/boot checks discovered: <commands; not yet run in audit phase>

## Architecture and request flow
<Current layer map and a concise request path. Distinguish source inspection from runtime evidence.>

## Route inventory
| Method | Path | Handler | Current response/status evidence | Mutation/danger/auth |
|---|---|---|---|---|

## Findings (highest severity first)
### [<SEVERITY>] <short title> — <file>:<line-range>
- Evidence: <specific observed code behavior; redact secrets>
- Scenario/impact: <concrete input/state → consequence; don't exploit>
- Why this severity: <rubric justification>
- Recommendation: <smallest safe correction>
- Compatibility: <route/response implications>

## Deprecated API review
- Verified deprecated/removed APIs: <symbol, version, official source, replacement; or “none verified”>
- Unverified candidates/limitations: <if any>

## Severity counts
| Critical | High | Medium | Low | Total |
|---:|---:|---:|---:|---:|

## Proposed MVC target
<Small layer/module mapping for this project; no edits yet.>

## Validation plan (not run in Phase 2)
<Isolated database/config, non-destructive boot and route checks; dangerous endpoints to reject safely.>

## Approval gate
No application code was changed. Awaiting explicit human confirmation before Phase 3.
```

## Acceptance checks

- Every finding has an exact file/line citation, scenario, severity rationale, and action.
- Findings are independently actionable; counts match the list.
- Route inventory comes from source and is clearly labeled as source-level unless runtime-tested.
- Deprecated API review is explicit and version-aware.
- Minimum finding counts requested by the project brief are reported honestly; no invented LOW findings to meet a quota.
- Phase 2 ends with a clear approval request and no application-code edit before approval.
