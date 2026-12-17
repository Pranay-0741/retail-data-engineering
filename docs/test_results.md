# Mandatory demonstration results

Functional results 01–09 and 11–12 are reported passed by the project author during Stage 9; original local evidence should be retained. Scenario 10 is directly supported by supplied terminal screenshots.

| ID | Scenario | Result / acceptance | Status |
|---|---|---|---|
| 01 | Five outlets, seven days missing | 35 missing/overdue, zero received | PASS (author verified) |
| 02 | Three identical submissions | One fact, two duplicate skips | PASS (author verified) |
| 03 | Late correction | 15-day simulated business-date difference; audit old/new values | PASS (author verified) |
| 04 | Year-on-year | SQL reconciliation and unavailable prior-year blank | PASS (author verified) |
| 05 | Onboarding | IND005 configured and dynamically discovered | PASS (author verified) |
| 06 | Midway failure | Rollback, retry, no duplicate facts | PASS (author verified) |
| 07 | Unexpected zero | Anomaly review, approved zero distinct from missing | PASS (author verified) |
| 08 | BI refresh failure | Committed warehouse preserved; failed and successful retry history | PASS (author verified) |
| 09 | Different outlet peaks | Consolidated peak from daily sums | PASS (author verified) |
| 10 | 500 outlets | 443 new outlets, 323390 inserts; duplicate replay passed | PASS (benchmark evidence) |
| 11 | Time zones/calendars | UTC conversion, DST, closure exclusion | PASS (author verified) |
| 12 | Six-month outlook | 336 pre-expansion forecast rows, 56 eligible outlets | PASS (author verified) |

Additional scale-specific incremental/failure isolation test: not run. Simulated dates do not represent actual elapsed time. Final post-scale BI and derived-table counts were not supplied. See scalability_results.md.
