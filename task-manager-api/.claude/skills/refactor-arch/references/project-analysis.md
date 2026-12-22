# Project analysis protocol

Use this checklist in Phase 1 without writing to application code.

## 1. Establish scope and stack

Inspect the project root and a bounded set of application files: manifests/lockfiles, README/run scripts, entry point, route registration, representative handlers, data models, persistence/configuration, and tests. Do not open ignored files without specific permission.

Record:

| Item | Evidence to capture |
|---|---|
| Domain and API purpose | README, route names, model/entity names |
| Language/runtime | file extensions and manifest/runtime pin |
| Framework | import/dependency and version |
| Persistence | driver/ORM, database kind, configuration source |
| Entrypoint and boot | module, command, required environment (names only) |
| Existing architecture | route/view, controller, service, model/repository, config, error layer |
| Tests and checks | discovered test files and manifest scripts; do not claim absent until searched |
| Security constraints | destructive handlers, arbitrary query execution, authentication boundaries; never invoke dangerous behavior |

Resolve version from the checked-in manifest/lockfile first. If a package version is only a range or not installed, say so; do not claim the resolved version. Never print secret values.

## 2. Map request flows and routes

Build a route inventory from explicit route decorators, router registrations, or framework route definitions. For each route capture:

- HTTP method and path (including path/query parameters)
- Handler/controller and downstream calls
- Success status and response shape, based on source or safe tests
- Expected validation/error statuses when evidenced
- Whether authentication/authorization is present
- Whether the endpoint can mutate/delete data or execute caller-supplied commands/queries

Trace representative flows end to end: request parsing → validation → domain orchestration → persistence → serialization/response. Mark each responsibility that is mixed into another layer. A route inventory derived only from source is a source-level contract, not runtime proof.

## 3. Review deprecated APIs precisely

Search for APIs explicitly marked deprecated by the project’s framework/library. For each candidate:

1. Record the exact symbol, callsite, package, and version declared/installed.
2. Check official migration/release documentation applicable to that version.
3. Distinguish “deprecated,” “removed,” “legacy but supported,” and “possible future change.”
4. State the current recommended replacement and compatibility caveat.
5. If the version or source cannot be established, mark “not verified” and do not count it as a confirmed finding.

Examples of candidates worth checking, not blanket findings: ORM query helpers such as `Query.get`, framework lifecycle hooks, old request APIs, and deprecated standard-library functions. Confirm against the actual version; names alone are insufficient.

## 4. Evidence and counting discipline

- Cite `path/to/file.ext:line` and a short, non-sensitive description of the relevant code.
- A finding may cite a compact line range when the behavior spans lines.
- Split findings only when they have independent causes/remediations. Do not count multiple symptoms of one root cause as separate findings.
- Severity describes impact in the observed context, not how ugly code looks.
- Count files examined and report any scope limitations.
- Separate confirmed findings, unverified observations, and recommendations.
