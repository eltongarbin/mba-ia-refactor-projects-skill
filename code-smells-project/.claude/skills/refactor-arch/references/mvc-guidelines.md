# MVC architecture guidelines

MVC is a responsibility model, not a requirement to create a fixed number of folders. Keep the design idiomatic for the framework and add services/repositories only where they improve cohesion or testability.

## Responsibilities

| Layer | Owns | Must avoid |
|---|---|---|
| **Model / Repository** | Entity definitions, persistence mapping, queries, storage-specific translation, data constraints | HTTP request/response objects, route registration, user-facing orchestration |
| **View / Route** | URL and method mapping, transport parsing, authentication middleware, response serialization/status/headers | SQL/ORM query construction, multi-step domain workflows, hidden business policy |
| **Controller** | Request-level orchestration: validate/normalize transport input, call domain/service operations, map outcomes to HTTP responses | Owning persistence details or becoming a second model |
| **Service (supporting layer)** | Domain rules and use cases, transaction boundary coordination, policy reusable outside HTTP | Framework-specific response objects and route registration |
| **Configuration/composition** | Read environment/config, construct dependencies, register routes and middleware, start server | Business logic, embedded production secrets |
| **Error boundary** | Consistent exception translation, safe client messages, internal diagnostics without sensitive data | Swallowing errors without rollback/observability or exposing stack traces/secrets |

## Dependency direction

Prefer `route/view → controller → service → repository/model → database`. Dependencies point inward: domain code should not import the web framework. In small applications, a controller may call a model directly for simple CRUD, but cross-entity workflows and transaction ownership belong in a cohesive service. Avoid abstract interfaces with only one trivial implementation unless a testing or platform boundary requires them.

## Compatibility and security

- Preserve the route table and status/payload contracts where they are safe and well-defined.
- Use request schemas/validation before domain calls. Enforce ownership and role authorization at the server boundary, not by trusting client-supplied IDs/roles.
- Use bound query parameters or ORM expressions; never interpolate untrusted values into executable SQL/commands.
- Exclude passwords, password hashes, tokens, payment data, and secrets from serialization and logs.
- Keep secrets/config out of source; validate required settings at startup without printing values.
- Bound list endpoints with pagination or a justified domain cap. Use joins/eager loading/aggregates to avoid query-per-row loops.
- Define transaction boundaries around one complete use case. Roll back on failure and return failure rather than a success-like response.
- Keep data migrations explicit and reversible where feasible. Do not automatically reset a database on startup.
- Use parameterized logs and safe error responses; internal diagnostic detail stays server-side.

## Stack adaptation

- **Flask:** application factory/composition module; Blueprints as routes; thin controller functions or controller modules; SQLAlchemy/SQLite models and repositories; services for multi-step workflows; centralized error handlers.
- **Express:** composition in app/server modules; routers map URL/method; controller functions use `req`/`res`; services implement use cases; repositories own SQL; middleware handles auth/validation/error translation.
- Other stacks should retain their conventions while preserving the dependency direction and responsibilities above.
