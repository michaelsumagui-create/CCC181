# Week 6: Indexes and `EXPLAIN ANALYZE`

## Before

![EXPLAIN ANALYZE before](screenshots/performance-before.png)

PostgreSQL did not use a `Seq Scan`: it used my Week 4 partial unique index `uq_tickets_one_active_per_student`, which only contains waiting and called tickets, so the 200,000 finished tickets were already skipped. But that index is on `student_id`, not `service_id`, so PostgreSQL read all 54 active tickets and then removed 34 of them with a filter (`Rows Removed by Filter: 34`). Execution time: 0.060 ms.

## After

![EXPLAIN ANALYZE after](screenshots/performance-after.png)

PostgreSQL used the new `ix_tickets_waiting` index with `Index Cond: (service_id = 2)`. It read only the 20 waiting tickets for service 2, with no filter and no rows removed. Execution time: 0.212 ms.

## Comparison

The after plan uses `ix_tickets_waiting` and goes straight to service 2's waiting tickets, instead of reading every active ticket and filtering out 34 of them. Both times are under a quarter of a millisecond, so the difference is noise: the after run was the first query after the migration, before the new index was cached (planning time 1.478 ms). Running it again gave a similar time. The real improvement is that the work no longer grows with the number of active tickets in other services, because the index is partial (only waiting rows, so it stays small) and composite (`service_id` first, then `created_at` for the sort).