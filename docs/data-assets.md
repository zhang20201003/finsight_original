# Data Assets

Do not commit production data to Git.

Recommended external locations:

| Asset | Default local path | Storage recommendation |
| --- | --- | --- |
| Wiki knowledge base | `/home/maoyd/wiki` | Backup archive or object storage |
| Downloaded PDFs | `/home/maoyd/report-finder-service/downloads` | Object storage or dated backup |
| PDF parser uploads | `/home/maoyd/pdf2md_web/uploads` | Dated backup |
| PDF parser results | `/home/maoyd/pdf2md_web/results` | Object storage, backup archive, or Git LFS only for tiny samples |
| Hermes sessions/logs/state | `/home/maoyd/.hermes/profiles/*` | Runtime only |
| SQLite/PostgreSQL snapshots | service data directories | Database backup tools |

Only small, sanitized examples should be placed under `examples/`.

