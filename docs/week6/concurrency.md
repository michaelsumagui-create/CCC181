# RegisTrak: Week 6 concurrency

## Part 5: Call next safely (FR-05)

### The race

The Week 4 Call next read the oldest waiting ticket, then updated it. If two staff members pressed Call next at the same moment, both requests could read the same ticket before either one saved. Both would call the same student, and the next student would be skipped.

### Test 1: `FOR UPDATE` (two psql terminals)

I ran this in both terminals, for service 2 (Certificate of Enrollment), which had tickets 22, 25 and 26 waiting:

```sql
BEGIN;
SELECT id FROM tickets WHERE service_id = 2 AND status = 'waiting'
ORDER BY created_at, id LIMIT 1 FOR UPDATE;
```

![FOR UPDATE test](screenshots/concurrency-for-update.png)

**What happened:** Terminal 1 returned ticket 22 and locked it. Terminal 2 printed `BEGIN` and then waited with no result. After I typed `COMMIT;` in Terminal 1, Terminal 2 continued and also returned ticket 22. Both staff members would have called the same student.

### Test 2: `FOR UPDATE SKIP LOCKED`

Same query, with `FOR UPDATE SKIP LOCKED` at the end.

![SKIP LOCKED test](screenshots/concurrency-skip-locked.png)

**What happened:** Terminal 1 returned ticket 22. Terminal 2 did not wait: it skipped the locked row and returned the next ticket, 25. Two staff members get two different tickets, which is what Call next needs.

## A race in my own setting: two requests creating the same student

**The race:** Gon taps **Join** twice while walking to class, or joins on his phone and laptop at the same moment. Both requests look up his Student ID, find no active ticket, and try to save. Without protection, RegisTrak could create two `students` rows with the same Student ID, or give Gon two waiting tickets (FR-09).

## Race Condition in RegisTrak

In RegisTrak, a race condition happens if a student double-taps **Join** or joins from two devices at the same second, creating two active tickets for one student, or if two staff members click **Call next** at the same time and call the same student. RegisTrak prevents both in PostgreSQL: the `UNIQUE` constraint on `students.id_number` and the partial unique index `uq_tickets_one_active_per_student` on `tickets(student_id)` for `waiting` and `called` rows block duplicate students and duplicate active tickets, while `with_for_update(skip_locked=True)` (`FOR UPDATE SKIP LOCKED`) in `call_next()` makes concurrent staff requests skip locked rows and call the next student in line.