/*
 * UniReserve: C4 model (Structurizr DSL)
 * Mission 01 · GPU reservation scope · matches docs/architecture.md v0.1 and docs/adr/ADR-001.md
 *
 * Render:  docker run -it --rm -p 8080:8080 -v "$PWD/diagrams:/usr/local/structurizr" structurizr/lite
 * Export:  "SystemContext" -> diagrams/context.svg · "Containers" -> diagrams/architecture_001.svg
 */
workspace "UniReserve" "GPU reservation system for the university (Software Engineering project)." {

    !identifiers hierarchical

    model {
        student = person "Student / Staff" "Finds free GPUs, books, claims and releases them."
        manager = person "Resource Manager" "Manages nodes, policies, quotas and certifications; approves requests; reads audit and reports."
        operator = person "Cluster Operator" "TECHNICIAN role: maintenance blocks; claims and releases on behalf of users."

        sso = softwareSystem "University SSO" "OIDC identity provider. Authenticates users; department and base role come from token claims." "External"
        mail = softwareSystem "University Mail" "SMTP server. Delivers notification e-mails; may be down without affecting bookings (QAS-6)." "External"

        uniReserve = softwareSystem "UniReserve" "Find, book, claim and release GPU nodes; approvals, quotas, maintenance, audit and reports." {
            web = container "Web Client" "Browser UI; signs users in via SSO (authorization code + PKCE)." "Thin SPA; Swagger UI in M02" "Web Browser"

            api = container "API" "Stateless REST API (OpenAPI 3.1). Modular monolith (ADR-001); scales out in M07." "Python 3.12, FastAPI, Uvicorn" {
                identity = component "identity" "Users, SSO claim mapping, scoped roles, authorisation policy." "Python module"
                catalog = component "catalog" "GPU nodes: descriptive attributes, GPU class, booking policy." "Python module"
                policy = component "policy" "Validator chain (BR-1…BR-8), certifications, GPU-hour quotas; strikes and suspension (BR-10) later. Defines the UsageReader port." "Python module"
                booking = component "booking" "Bookings, state machine, availability, approvals, claim/release, maintenance, retire, capacity changes." "Python module"
                audit = component "audit" "Append-only audit entries, written in the caller's transaction." "Python module"
                notification = component "notification" "Outbox table, message templates, mail delivery." "Python module"
                reporting = component "reporting" "Utilisation reports via read-only database views." "Python module"
            }

            worker = container "Worker" "Expiry, no-show, auto-complete, reminders, outbox delivery, invariant checker." "Python 3.12, same image as API"
            db = container "Database" "Single source of truth: bookings, catalogue, policy, audit, outbox, idempotency keys. All invariant checks run here." "PostgreSQL 16" "Database"
            cache = container "Cache" "Availability cache, TTL ≤ 5 s, invalidated after commit (ADR-003, planned)." "Redis 7" "Planned"
        }

        # Context
        student -> uniReserve.web "Uses" "HTTPS"
        manager -> uniReserve.web "Uses" "HTTPS"
        operator -> uniReserve.web "Uses" "HTTPS"

        # Containers
        uniReserve.web -> sso "Signs users in" "OIDC + PKCE"
        uniReserve.web -> uniReserve.api "Calls" "REST/JSON + bearer token, HTTPS"
        uniReserve.api -> sso "Validates JWTs (cached JWKS)" "HTTPS"
        uniReserve.api -> uniReserve.db "Reads/writes: one transaction per command" "SQL/TCP"
        uniReserve.api -> uniReserve.cache "Reads cache" "RESP"
        uniReserve.worker -> uniReserve.db "Claims due work (FOR UPDATE SKIP LOCKED)" "SQL/TCP"
        uniReserve.worker -> mail "Sends e-mails" "SMTP"

        # Components (dependency rules of ADR-001 §3.2)
        uniReserve.web -> uniReserve.api.identity "GET /me" "REST/JSON"
        uniReserve.web -> uniReserve.api.catalog "Resource endpoints" "REST/JSON"
        uniReserve.web -> uniReserve.api.policy "Quota and certification endpoints" "REST/JSON"
        uniReserve.web -> uniReserve.api.booking "Booking, availability, approval, maintenance endpoints" "REST/JSON"
        uniReserve.web -> uniReserve.api.reporting "Report endpoints" "REST/JSON"

        uniReserve.api.identity -> sso "Validates JWTs (cached JWKS)" "HTTPS"
        uniReserve.api.catalog -> uniReserve.api.identity "authorize()"
        uniReserve.api.policy -> uniReserve.api.catalog "get_resource()"
        uniReserve.api.booking -> uniReserve.api.policy "validate(); UsageReader implemented by booking"
        uniReserve.api.booking -> uniReserve.api.audit "record(session, transition)"
        uniReserve.api.booking -> uniReserve.api.notification "enqueue(session, message)"
        uniReserve.api.booking -> uniReserve.cache "Reads availability (planned)" "RESP"

        uniReserve.api.identity -> uniReserve.db "Own tables" "SQL"
        uniReserve.api.catalog -> uniReserve.db "Own tables" "SQL"
        uniReserve.api.policy -> uniReserve.db "Own tables" "SQL"
        uniReserve.api.booking -> uniReserve.db "Own tables; per-node lock" "SQL"
        uniReserve.api.audit -> uniReserve.db "Own tables (append-only)" "SQL"
        uniReserve.api.notification -> uniReserve.db "Outbox table" "SQL"
        uniReserve.api.reporting -> uniReserve.db "Read-only views" "SQL"

        deploymentEnvironment "Local" {
            deploymentNode "Developer machine" "One `docker compose up` (NFR-PORT-1)." "Docker Compose" {
                deploymentNode "api" "Port 8000" "unireserve:<git-sha> (uvicorn app.main:app)" {
                    containerInstance uniReserve.api
                }
                deploymentNode "worker" "" "unireserve:<git-sha> (python -m workers.main)" {
                    containerInstance uniReserve.worker
                }
                deploymentNode "postgres" "Alembic migrations on start" "postgres:16" {
                    containerInstance uniReserve.db
                }
                deploymentNode "redis" "Compose profile 'cache', off by default" "redis:7" "Planned" {
                    containerInstance uniReserve.cache
                }
                deploymentNode "keycloak" "Fake university SSO with test users" "quay.io/keycloak/keycloak" {
                    softwareSystemInstance sso
                }
                deploymentNode "mailpit" "Fake SMTP; tests read sent mails via its API" "axllent/mailpit" {
                    softwareSystemInstance mail
                }
            }
        }
    }

    views {
        systemContext uniReserve "SystemContext" "UniReserve: System context (C4 Level 1)" {
            include *
            autoLayout tb
        }

        container uniReserve "Containers" "UniReserve: Container view (C4 Level 2)" {
            include *
            autoLayout lr
        }

        component uniReserve.api "Components" "API: Component view (C4 Level 3), dependency rules of ADR-001 §3.2" {
            include *
            autoLayout lr
        }

        deployment uniReserve "Local" "LocalDeployment" "Local deployment (Mission 02)" {
            include *
            autoLayout lr
        }

        styles {
            element "Person" {
                shape Person
                background #08427b
                color #ffffff
            }
            element "Software System" {
                background #1168bd
                color #ffffff
            }
            element "External" {
                background #8a8a8a
                color #ffffff
            }
            element "Container" {
                background #1168bd
                color #ffffff
            }
            element "Component" {
                background #85bbf0
                color #000000
            }
            element "Web Browser" {
                shape WebBrowser
            }
            element "Database" {
                shape Cylinder
            }
            element "Planned" {
                background #e8f1fb
                color #1168bd
                border dashed
            }
        }
    }
}
