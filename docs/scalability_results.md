# Scalability benchmark — 17 December 2026

| Metric | Expansion | Duplicate replay |
|---|---:|---:|
| Registered outlets | 500 | 500 |
| New configurations | 443 | 0 |
| Files processed | 443 | 443 |
| Rows read | 323390 | 323390 |
| Inserted | 323390 | 0 |
| Updated | 0 | 0 |
| Skipped | 0 | 323390 |
| Rejected | 0 | 0 |
| Failed/rejected batches | 0 | 0 |
| Fact rows before | 40890 | 364280 |
| Fact rows after | 364280 | 364280 |
| Elapsed seconds | 168.394 | 97.630 |
| Rows read/sec | 1920.44 | 3312.39 |
| Rows inserted/sec | 1920.44 | 0 |
| Result | PASS | PASS |

The generator produced 500 sources, 365,000 rows, 14 countries, five regions, Jan 2025–Dec 2026. The existing 57 configurations were preserved; 443 new sources were processed. The 57 include IND005, activated in 2027. Expected historical count is 364,270, with ten existing demonstration records; total 364,280 is directly observed. The timed loop excludes source generation and configuration preparation. This is a local sequential CSV-to-MySQL benchmark, not a distributed load test. Baseline ingestion previously reported 40,880 rows in 16.07 seconds; timings are not strictly comparable because setup and data volumes differ.

Stage 10.6 (additional incremental/failure test at scale) was intentionally skipped. Earlier functional tests demonstrated these capabilities. Post-expansion deadline count, forecast count and Power BI refresh duration were not supplied; expected forecast count is 2,994 for 499 eligible outlets, subject to successful regeneration and verification.

Evidence: [generation](evidence/scalability/01_generation.png), [expansion](evidence/scalability/02_expansion.png), [duplicate replay](evidence/scalability/03_duplicates.png).
