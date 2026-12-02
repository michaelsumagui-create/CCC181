# RegisTrak: Week 6 queries

## Part 2: Joins: the staff dashboard in one query

| | Before | After |
| --- | --- | --- |
| SELECT statements for one `/staff` load | 11 | 4 |
| Queries for the active queue | 1 + 1 per student | 1 |

**Before:** the template read `t.student.name` for each row, so SQLAlchemy ran one extra `SELECT ... FROM students` per student (7 extra for 7 students). This is the N+1 problem.

**After:** `queries.py` loads the queue with one `JOIN` of `tickets`, `students` and `services`, using `text()` and the named parameter `:service_id` (no f-strings). The 4 queries are the active queue, completed list, waiting per service and service list, and the count stays the same however many students are waiting.

### Active queue (`WAITING_LIST`)

```sql
SELECT t.id,
       st.name       AS person,
       st.id_number  AS id_number,
       s.name        AS service,
       t.status,
       t.created_at,
       t.created_at < now() - (
           SELECT AVG(called_at - created_at)
           FROM tickets
           WHERE called_at IS NOT NULL
       ) AS waiting_long
FROM tickets t
JOIN students st ON st.id = t.student_id
JOIN services s  ON s.id  = t.service_id
WHERE t.status IN ('waiting', 'called')
  AND (CAST(:service_id AS integer) IS NULL OR t.service_id = :service_id)
ORDER BY t.created_at, t.id;
```

### Completed list (`COMPLETED_LIST`)

```sql
SELECT t.id,
       st.name AS person,
       s.name  AS service,
       t.status
FROM tickets t
JOIN students st ON st.id = t.student_id
JOIN services s  ON s.id  = t.service_id
WHERE t.status IN ('served', 'no-show', 'left')
  AND (CAST(:service_id AS integer) IS NULL OR t.service_id = :service_id)
ORDER BY t.id DESC;
```

### Row-count check

| Check | Result |
| --- | --- |
| `SELECT count(*) FROM tickets WHERE status IN ('waiting', 'called');` | 6 |
| Rows in the Active queue on `/staff` (All services) | 6 |
| Same? | Yes |

---

## Part 3: Window function: position in line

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

---

## Part 4: Reports: aggregates, a CTE and a subquery

### 4a. Daily summary (`DAILY_SUMMARY`)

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

### 4b. Today by service (`SERVICES_TODAY`)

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

### 4c. Scalar subquery (`waiting_long`)

```sql
t.created_at < now() - (
    SELECT AVG(called_at - created_at)
    FROM tickets
    WHERE called_at IS NOT NULL
) AS waiting_long
```

### 4d. Staff persona report: students who left before being served (`LEFT_BEFORE_SERVED`)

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

### 4e. Expected vs. Actual Hand-Count Check (2026-12-02)

| Query | Expected (by hand) | Actual | Match? |
| --- | --- | --- | --- |
| Daily summary, today | joined 5, served 2, no-show 0, left 1, 40.0% | joined 5, served 2, no-show 0, left 1, 40.0% | Yes |
| Today by service | Certificate of Enrollment 3, Transcript of Records 2, Enrollment / Change of Subjects 0 | Certificate of Enrollment 3, Transcript of Records 2, Enrollment / Change of Subjects 0 | Yes |
| Left before served, today | Transcript of Records: joined 2, left 1, 50.0% | Transcript of Records: joined 2, left 1, 50.0% | Yes |
