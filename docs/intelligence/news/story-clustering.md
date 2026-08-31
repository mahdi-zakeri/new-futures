# Story clustering

An **article** is one publisher item. A **story** groups similar titles in a 12h window with overlapping primary asset (Jaccard ≥ 0.55).

Events also cluster by `asset|eventType|6h` (legacy AI sidecar key) so one event → one news signal.

Confirmation uses independent `source_id` / content hashes, not copy count.
