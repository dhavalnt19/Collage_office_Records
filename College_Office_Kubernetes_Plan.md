# Collage Office Records · Kubernetes and recovery
**HP Z2 | Single building | 10+ staff | Local network | 21 December 2026**

## Decision

Use a dedicated Ubuntu server. Windows Docker Compose does not run these pods. The target is three to six web pods plus separate database, backup and HTTPS services. Extra pods do not back up the database. Follow [Office deployment](OFFICE-DEPLOYMENT.md) for installation. The table below describes single-node recovery limits.

| Incident | What helps | Remaining limit |
|---|---|---|
| A web process exits | Kubernetes replaces a failed pod to maintain the requested number of copies. | Requests in flight can fail. |
| A running server hangs | Kubernetes checks liveness and can restart a stuck container. | A long legitimate request can trigger a poorly tuned probe. |
| A course page returns an error | Reproduce the failing request, review the traceback, test the fix and deploy a new image. | A working health endpoint cannot prove that every page works. |
| PostgreSQL is unavailable | Readiness removes the web pods from service until database access returns. | All web replicas still share one database. |
| Z2 loses power or its drive fails | UPS, separate encrypted backups, spare host and tested recovery instructions. | Pods on the same workstation fail together. |
