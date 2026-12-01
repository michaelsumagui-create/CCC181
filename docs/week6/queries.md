# RegisTrak: Week 6 queries

## Part 2: Staff dashboard in one query (FR-04, FR-08, FR-12)

| | Before | After |
| --- | --- | --- |
| SELECT statements for one `/staff` load | 11 | 4 |
| Queries for the active queue | 1 + 1 per student | 1 |

**Before:** the template read `t.student.name` for each row, so SQLAlchemy ran one extra `SELECT ... FROM students` per student (7 extra for 7 students). This is the N+1 problem.

**After:** `queries.py` loads the queue with one `JOIN` of `tickets`, `students` and `services`, using `text()` and the named parameter `:service_id` (no f-strings). The 4 queries are the active queue, completed list, waiting per service and service list, and the count stays the same however many students are waiting.

### Row-count check

| Check | Result |
| --- | --- |
| `SELECT count(*) FROM tickets WHERE status IN ('waiting', 'called');` | 6 |
| Rows in the Active queue on `/staff` (All services) | 6 |
| Same? | Yes |