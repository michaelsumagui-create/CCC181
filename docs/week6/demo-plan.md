# RegisTrak: Week 6 demo plan

Initial presentation: web app and API (7 minutes). The final demonstration adds 2 to 3 minutes for the Flutter app, plus fixes from the feedback on the initial presentation.

| Time | Part | What I will show |
| --- | --- | --- |
| 1 min | **Problem** | MSU-IIT Registrar's Office. Gon (student) misses classes standing in line; Killua (staff) struggles to know whose turn is next. MVP: join, see your place, leave; staff call, serve and finish tickets, all saved in PostgreSQL. |
| 2 min | **User flow** | On a phone-width browser: join Certificate of Enrollment and see My place ("You are number 2 of 2 in line"). Then on `/staff`: Call next for that service, and Serve. My place updates within 10 seconds without a reload. |
| 1 min | **Data** | The ERD (students, services, tickets), one ticket row in psql, and the Reports page (daily summary, today by service, and students who left before being served). |
| 2 min | **API** | Run the RegisTrak API collection in the Postman Collection Runner (27 requests, all tests passing). Then send `POST /api/v1/tickets` for a student who already has a ticket: **409** with a `Location` header to the existing ticket. |
| 1 min | **Code** | `call_next()` in `queries.py`: `FOR UPDATE SKIP LOCKED` makes two staff members get two different tickets. |

## Failure plan

- Before my turn: start Docker Desktop, run `docker compose up -d` and check `docker compose ps` shows **healthy**, start Flask, and join 4 or 5 test tickets across services.
- Open all tabs in advance: `/join` (phone width), My place, `/staff`, `/staff/reports`, Postman with the collection, and a psql terminal.
- If anything fails (network, Docker, laptop), show the screenshots in `docs/week6/screenshots/` and `docs/week6/report.md` on GitHub.
- If the computer slept, restart Docker Desktop first (the database port can stop working after sleep).

## Practised answers

**Data: Why these tables and keys? What happens on delete?**
A student, a service and one visit are different things, so they are three tables. A ticket only stores `student_id` and `service_id`, so a name is stored once. Both foreign keys use `ON DELETE RESTRICT`: a student or service with tickets cannot be deleted, so the history stays correct; staff switch a service off instead. Leaving the queue is a soft delete (`status = 'left'`), and only a mistaken ticket is hard deleted.

**Queries: Walk me through this join. Where is your index used?**
The dashboard joins `tickets` to `students` and `services` on their ids, keeps waiting and called tickets, and orders by `created_at, id`. One query replaced 11 (the N+1 problem). The partial index `ix_tickets_waiting (service_id, created_at) WHERE status = 'waiting'` is used by the waiting-line query: `EXPLAIN ANALYZE` showed a Bitmap Index Scan on it, with no rows filtered out.

**Concurrency: What if two users do this at the same moment?**
Two staff pressing Call next: `FOR UPDATE SKIP LOCKED` locks the first waiting ticket, so the second request skips it and gets the next one. Two Join requests for the same student: the UNIQUE constraint on `students.id_number` and the partial unique index (one waiting or called ticket per student) make the second one fail, and the app answers 409.

**API design: Why this status code? Why PATCH and not PUT?**
201 with `Location` for a new ticket; 400 when the body cannot be read; 422 when the JSON is valid but the values are wrong; 409 when the request conflicts with the ticket's current state, such as serving a ticket that is still waiting. PATCH because a client changes only one field (the status); PUT would replace the whole ticket.

**Validation: What stops bad data if someone skips your form?**
Three layers. The browser checks the form, Flask and the API validate again (Student ID format, name length, active service), and PostgreSQL has the final say: CHECK constraints, UNIQUE, NOT NULL, foreign keys and the partial unique index.

**Process: Show the issue, branch and pull request for this feature.**
Issue #5 "Week 6: queries, reports and REST API", branch `feature/week6-api`, every commit ends with `(#5)`, and the pull request into `main` closes #5. The merge is tagged `week6`.