# Canonical public registry and Godot integration (staging)

This read-only change projects the exact frozen public registry and new native publications into /data/documents-2026.json and its web alias. The historical records and source normalization report stay unchanged; live_projection states the current counts. The compact API uses the same reviewed metadata for native records. Raw historical bytes remain under /snapshot/. No new database table or data mutation in this change.

Godot projection uses explicit incoming state-record classification and explicit issue date, never infers it from a timeline date. The only approved native issue date currently implemented is the previously reviewed outgoing Advent application; it must not appear in Godot. No real native incoming document has been tested. Generic durable issue-date provenance and stable historical backfill numbering remain incomplete. The previous database migration request was blocked and was not retried. Historical Godot count stays 193. Existing analytics remain separate. Production domain and old workflow stay untouched.

Tests include identity/digest mismatch, direction mismatch, unknown metadata, synthetic incoming rendering, API agreement and fallback. Frozen archive verification reads intentional dynamic paths under /snapshot/. Deployment remains staging-only.
