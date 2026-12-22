# Anti-pattern catalog

Use the severity rubric as a starting point; elevate or lower only with evidence of actual impact in the target system. Avoid duplicates and speculative findings.

## Severity rubric

| Severity | Meaning |
|---|---|
| **CRITICAL** | Directly exploitable, unauthenticated path to arbitrary code/query execution or destructive access at meaningful scale; active compromise or catastrophic data exposure. |
| **HIGH** | Serious security/data-integrity failure with a concrete reachable scenario, broad sensitive-data exposure, authentication bypass, or loss of critical writes. |
| **MEDIUM** | Material correctness, reliability, performance, or maintainability risk likely to affect real flows, but with bounded impact or prerequisites. |
| **LOW** | Localized cleanup, dead code, duplication, minor inefficiency, or small quality issue with limited direct user impact. |

Do not infer exposure from a hardcoded example value alone: determine whether it is a live credential, secret, or merely a placeholder. Do not include secret values in reports.

## Catalog

| ID / pattern | Typical severity | Detection signals | Evidence and impact test |
|---|---|---|---|
| A1. Untrusted query/command execution | CRITICAL–HIGH | Request data concatenated into SQL, shell, template, or evaluator; public admin endpoint accepts arbitrary query text | Show the input-to-execution path, reachable route/auth boundary, and possible read/write/command scope. Never exploit it. |
| A2. Unauthenticated destructive/admin operation | CRITICAL–HIGH | Public route resets/deletes data, changes privileged state, or invokes sensitive operations without authorization | Verify the route registration and handler effect; describe the attack path without executing it. |
| A3. Authentication/authorization bypass | HIGH | Existing account selected by caller-controlled identifier without proof; caller can assign/modify privileged role; missing object-level checks | Name the protected action and exact missing verification. Avoid asserting impact if the operation is intentionally public. |
| A4. Sensitive data exposure | HIGH | Password/hash, token, payment data, secret, or internal infrastructure details returned/logged | Trace the value to response/log boundary. Sanitize evidence and never echo actual secrets. |
| A5. Insecure credential storage or verification | HIGH | Plaintext/reversible/fast general hash for passwords; weak or fake token/auth mechanism | Verify algorithm and callsites; state affected credential flow. |
| A6. Missing transaction/rollback for multi-write use case | MEDIUM–HIGH | Related writes/stock changes/payments occur without atomic transaction or rollback | Give a concrete failure point that can leave inconsistent records; assess financial/data scope. |
| A7. HTTP/controller fatness or layer inversion | MEDIUM | Route handles validation, business decisions, database operations, serialization, and logging in one function/module | Identify distinct responsibilities and change pressure; architectural smell alone is not a security finding. |
| A8. N+1 or unbounded data access | MEDIUM | Query inside a loop, full-table materialization for aggregate/filter, pagination absent on growing collection | Estimate query count or memory growth from code; confirm there is no bounded domain constraint. |
| A9. Deprecated/removed API use | MEDIUM (impact-dependent) | Symbol documented as deprecated/removed for declared version | Confirm exact dependency version and official migration guidance; report replacement and realistic compatibility risk. |
| A10. Weak input/domain invariants | MEDIUM | No range/type/ownership checks, negative quantities accepted, unchecked parsing or invalid transitions | Provide a concrete request that yields wrong state, unhandled error, or unsafe behavior. |
| A11. Dead code, unused import/state, duplication | LOW | Imported symbol never referenced, unused mutable state/config, duplicate logic | Search all scoped files/references before claiming deadness. Explain maintenance or small runtime cost. |
| A12. Minor efficiency/error-consistency issue | LOW–MEDIUM | Redundant query, broad exception with no diagnostics, inconsistent response style | Tie to a concrete localized effect; do not promote severity without impact evidence. |

## Review checklist

- Security: injection, dangerous administration, authN/authZ, secrets, credential storage, information leakage.
- Data correctness: validation/invariants, transaction boundaries, concurrency, referential integrity, state transitions.
- Performance: N+1, unbounded reads, repeated computation, missing pagination.
- Architecture: mixed responsibilities, persistence in routes, domain rules in serializers, global mutable state.
- Compatibility/quality: deprecated APIs, error contracts, duplicate/dead code, config and entrypoint clarity.
