# RegisTrak: Week 6 Report

## 1. Title details

- **App name:** RegisTrak
- **Setting:** MSU-IIT Registrar's Office. A virtual queue where students join a line for registrar services and staff call and manage tickets.
- **Full name:** Michael S. Sumagui
- **Student ID:** 2023-3802
- **Section:** CS3B
- **Date:** December 8, 2026
- **Pull request:** [#5](https://github.com/michaelsumagui-create/CCC181/pull/6)
- **Issue:** #5

## 2. Plan

Full plan: [plan.md](plan.md) · API documentation: [docs/api.md](../api.md)

Before writing code, I listed the questions RegisTrak must answer and who asks them: Killua needs the active queue with names and services, daily counts, today's tickets per service, who has waited longer than average, and how many students left before being served. Gon needs his place in his service's line. I then designed a REST API under `/api/v1` with plural nouns and the action in the HTTP method, covering tickets, services, call next and my setting's own resource, students. I added two requirements: FR-15 (delete a mistaken ticket) and FR-16 (daily report).

## 3. Queries

All queries are in `queries.py`, written with `text()` and named parameters, never f-strings. Full SQL: [queries.md](queries.md).

### Join: the staff dashboard in one query (FR-04, FR-08)

```sql
SELECT t.id, st.name AS person, st.id_number, s.name AS service,
       t.status, t.created_at
FROM tickets t
JOIN students st ON st.id = t.student_id
JOIN services s  ON s.id  = t.service_id
WHERE t.status IN ('waiting', 'called')
  AND (CAST(:service_id AS integer) IS NULL OR t.service_id = :service_id)
ORDER BY t.created_at, t.id;
```

![Staff dashboard](screenshots/dashboard.png)

One `/staff` page load went from **11** SELECT statements to **4**. Before, the template loaded each student with its own query (the N+1 problem). The row-count check matched: 6 in psql and 6 on the dashboard.

### Window function: position in line (FR-02)

```sql
WITH line AS (
    SELECT id,
           ROW_NUMBER() OVER (PARTITION BY service_id ORDER BY created_at, id) AS position,
           COUNT(*)     OVER (PARTITION BY service_id)                         AS in_line
    FROM tickets
    WHERE status = 'waiting'
)
SELECT position, in_line FROM line WHERE id = :ticket_id;
```

![My place](screenshots/my-place.png)

Positions restart for each service, and `id` breaks ties. The CTE numbers every waiting ticket first, then picks one.

### Report 1: daily summary (FR-12, FR-16)

```sql
WITH daily AS (
    SELECT (created_at AT TIME ZONE 'Asia/Manila')::date AS day,
           COUNT(*)                                     AS joined,
           COUNT(*) FILTER (WHERE status = 'served')    AS served,
           COUNT(*) FILTER (WHERE status = 'no-show')   AS no_show,
           COUNT(*) FILTER (WHERE status = 'left')      AS left_queue
    FROM tickets
    GROUP BY 1
)
SELECT day, joined, served, no_show, left_queue,
       ROUND(100.0 * served / joined, 1) AS served_pct
FROM daily
ORDER BY day DESC
LIMIT 7;
```

### Report 2: today by service (FR-10, FR-16)

```sql
SELECT s.name,
       COUNT(t.id) AS tickets,
       AVG(t.called_at - t.created_at) AS avg_wait
FROM services s
LEFT JOIN tickets t
       ON t.service_id = s.id
      AND (t.created_at AT TIME ZONE 'Asia/Manila')::date
          = (now() AT TIME ZONE 'Asia/Manila')::date
GROUP BY s.name
ORDER BY tickets DESC, s.name;
```

The date condition is in `ON`, not `WHERE`, so services with no tickets today still show 0.

### Subquery: waiting longer than average (FR-04)

```sql
t.created_at < now() - (
    SELECT AVG(called_at - created_at)
    FROM tickets
    WHERE called_at IS NOT NULL
) AS waiting_long
```
![Waiting long badge](screenshots/waiting-long.png)

This column is part of the dashboard query, and waiting rows where it is true show a **Waiting long** badge. In the screenshot, the tickets from Dec 07 had waited about a day, which is longer than the average wait of all called tickets, so they are flagged.

### Killua's report: students who left before being served (FR-07, FR-16)

```sql
SELECT (t.created_at AT TIME ZONE 'Asia/Manila')::date  AS day,
       s.name                                          AS service,
       COUNT(*)                                        AS joined,
       COUNT(*) FILTER (WHERE t.status = 'left')       AS left_queue,
       ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'left') / COUNT(*), 1) AS left_pct
FROM tickets t
JOIN services s ON s.id = t.service_id
WHERE (t.created_at AT TIME ZONE 'Asia/Manila')::date
      > (now() AT TIME ZONE 'Asia/Manila')::date - 7
GROUP BY 1, s.name
HAVING COUNT(*) FILTER (WHERE t.status = 'left') > 0
ORDER BY day DESC, left_queue DESC, service;
```

![Reports page](screenshots/reports.png)

This is the report from my Week 4 reflection. `HAVING` keeps only the days and services where someone left, so the registrar sees where students give up waiting.

## 4. Correctness

Test data, all created today: 3 tickets for Certificate of Enrollment and 2 for Transcript of Records. I served 2 Certificate of Enrollment tickets, and 1 Transcript of Records student left.

| Query | Expected (by hand) | Actual | Match? |
| --- | --- | --- | --- |
| Daily summary, today | joined 5, served 2, no-show 0, left 1, 40.0% | joined 5, served 2, no-show 0, left 1, 40.0% | Yes |
| Today by service | Certificate of Enrollment 3, Transcript of Records 2, Enrollment / Change of Subjects 0 | Certificate of Enrollment 3, Transcript of Records 2, Enrollment / Change of Subjects 0 | Yes |
| Left before served, today | Transcript of Records: joined 2, left 1, 50.0% | Transcript of Records: joined 2, left 1, 50.0% | Yes |

## 5. Concurrency

Full notes: [concurrency.md](concurrency.md)

With `FOR UPDATE`, Terminal 1 locked ticket 22. Terminal 2 waited, and after Terminal 1 committed, it returned the same ticket 22: both staff would call the same student.

![FOR UPDATE test](screenshots/concurrency-for-update.png)

With `FOR UPDATE SKIP LOCKED`, Terminal 2 did not wait: it skipped the locked ticket 22 and returned ticket 25. `call_next()` uses `with_for_update(skip_locked=True)`, so two staff members always get two different tickets.

![SKIP LOCKED test](screenshots/concurrency-skip-locked.png)

**The race in my own setting:** Gon double-taps Join, or joins from his phone and laptop at the same moment. The `UNIQUE` constraint on `students.id_number` and the partial unique index `uq_tickets_one_active_per_student` stop a second student row or a second active ticket. The second request fails at commit with an `IntegrityError`, which the app turns into a friendly message (web) or a 409 (API).

## 6. Performance

Full notes: [performance.md](performance.md)

Test data: 200,000 finished tickets over 90 days, plus 50 waiting tickets (one per test student, because of the partial unique index).

| | Before | After |
| --- | --- | --- |
| Index used | `uq_tickets_one_active_per_student` | `ix_tickets_waiting` |
| Rows removed by filter | 34 | 0 |
| Execution time | 0.060 ms | 0.212 ms |

![Before](screenshots/performance-before.png)
![After](screenshots/performance-after.png)

There was no `Seq Scan` before, because my Week 4 partial unique index already holds only waiting and called tickets. But it is on `student_id`, so PostgreSQL read all 54 active tickets and filtered out 34. After the migration, it used `ix_tickets_waiting` with `Index Cond: (service_id = 2)` and read only that service's waiting tickets. Both times are under a quarter of a millisecond, so the difference is noise; the after run was the first query after the migration. The migration `ddae483db3f0_add_ticket_indexes.py` adds `ix_tickets_waiting`, `ix_tickets_student_id` and `ix_tickets_created_at`, and the rebuild from scratch (`docker compose down -v`, `db upgrade`, `seed`) worked.

## 7. API

Full documentation: [docs/api.md](../api.md)

| Method and path | Purpose | Success | Errors | Requirement |
| --- | --- | --- | --- | --- |
| `GET /api/v1/services` | List active services | 200 | 405 | FR-01 |
| `GET /api/v1/tickets` | List tickets, filtered and paged | 200 | 400 | FR-04, FR-08, FR-12 |
| `POST /api/v1/tickets` | Join the queue | 201 | 400, 409, 422 | FR-01, FR-09 |
| `GET /api/v1/tickets/{id}` | One ticket with its position | 200 | 404 | FR-02 |
| `PATCH /api/v1/tickets/{id}` | Change status | 200 | 404, 409, 422 | FR-05, FR-06, FR-07 |
| `DELETE /api/v1/tickets/{id}` | Remove a mistaken ticket | 204 | 404 | FR-15 |
| `POST /api/v1/services/{id}/call-next` | Call the oldest waiting ticket for a service | 200 | 404, 409 | FR-05 |
| `GET /api/v1/students` | List students, paged | 200 | 405 | FR-09 |
| `GET /api/v1/students/{id_number}/tickets` | One student's ticket history | 200 | 404 | FR-09, FR-12 |
| `PATCH /api/v1/students/{id_number}` | Correct a student's name | 200 | 400, 404, 422 | FR-01, FR-09 |

Every error has the same JSON shape: `{"status": ..., "title": ..., "errors": {...}}`. HTML pages still show Flask's normal error pages.

![API success](screenshots/api-success.png)
![API error](screenshots/api-error.png)

## 8. Tests

The Postman collection [RegisTrak.postman_collection.json](RegisTrak.postman_collection.json) has 27 requests, with a success and a failure request for every endpoint. It runs top to bottom as a story and cleans up its own test data. All 59 tests passed in the Collection Runner.

![Postman Collection Runner](screenshots/postman-runner.png)

## 9. Reflection

**Hardest part:** The test data for the indexes. The instructions' insert made 10% of 200,000 tickets "waiting", but my partial unique index allows only one waiting or called ticket per student, so PostgreSQL would reject the whole insert. I had to insert finished tickets first, then one waiting ticket per test student. My "before" plan also did not show a Seq Scan, because my Week 4 index already helped, and I had to understand why.

**One thing I would change in my API before the Flutter app uses it:** `ticket_json` calls `queue_position()` once per ticket, so a list of 20 tickets runs 21 queries (another N+1). I would compute every position in the list query with the same window function, so the Flutter app's waiting list loads with one query.

## 10. Declaration

I use Claude for this activity. I used it to help me organize the steps, correct my code, and explain the meaning of each section of the instructions. It also helped me fix bugs and errors and clarified parts I didn't understand. I was able to arrange the Postman collection and its test scripts with its assistance. Everything was tested and run by me.