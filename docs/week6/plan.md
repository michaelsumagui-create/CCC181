# RegisTrak: Week 6 plan

Personas: **Gon** (student waiting) and **Killua** (registrar staff), from [docs/week3/personas.md](../week3/personas.md).
Requirements: [docs/requirements.md](../requirements.md)

## 1a. The questions my app asks

| Question | Who asks | Requirement | Kind of query |
| --- | --- | --- | --- |
| Who is waiting or being served, with their name, Student ID and service, in order? | Staff (Killua) | FR-04, FR-08 | JOIN of three tables (`tickets`, `students`, `services`) |
| What number am I in line, out of how many people waiting? | Student (Gon) | FR-02 | Window function (`ROW_NUMBER()` and `COUNT(*) OVER ()`) |
| How many tickets were created, served, marked no-show or left each day? | Staff (Killua) | FR-12, FR-16 | Aggregate with `FILTER`, in a CTE |
| Which services had tickets today, including services with none? | Staff (Killua) | FR-10, FR-16 | `LEFT JOIN` with `GROUP BY` |
| Who has been waiting longer than the average wait right now? | Staff (Killua) | FR-04 | Scalar subquery |
| **Staff report:** How many students left the queue before being served, per service, per day? | Staff (Killua) | FR-07, FR-16 | Aggregate with `FILTER` and `GROUP BY` service and day |

The last row is the report Killua wants (from my Week 4 reflection). It shows which services lose the most students while waiting, so the registrar knows when another counter is needed. The data already exists, because leaving the queue is a soft delete (`status = 'left'`).

## 1b. My API endpoints

All paths start with `/api/v1`, use plural nouns, and put the action in the HTTP method.

| Method and path | Purpose | Success | Errors | Requirement |
| --- | --- | --- | --- | --- |
| `GET /api/v1/services` | List services (active only, or all with `?all=true` for staff) | 200 | 400 | FR-01, FR-11 |
| `POST /api/v1/services` | Add a service | 201 | 400, 409 | FR-11 |
| `PATCH /api/v1/services/{id}` | Rename a service or switch it on or off | 200 | 400, 404, 409 | FR-11 |
| `GET /api/v1/tickets?status=waiting&service_id=1&page=1` | List tickets, filtered by status and service, and paged | 200 | 400 | FR-04, FR-08, FR-12 |
| `POST /api/v1/tickets` | Join the queue | 201 | 400, 409, 422 | FR-01, FR-09 |
| `GET /api/v1/tickets/{id}` | One ticket with its position and the number waiting | 200 | 404 | FR-02 |
| `PATCH /api/v1/tickets/{id}` | Change status (call, serve, no-show, leave) | 200 | 404, 409, 422 | FR-05, FR-06, FR-07 |
| `DELETE /api/v1/tickets/{id}` | Remove a mistaken ticket | 204 | 404 | FR-15 |
| `POST /api/v1/services/{id}/call-next` | Call the oldest waiting ticket for a service | 200 | 404, 409 | FR-05 |
| `GET /api/v1/students?limit=20&offset=0` | List students, paged | 200 | 400 | FR-09 |
| `GET /api/v1/students/{id_number}/tickets` | One student's ticket history | 200 | 404 | FR-09, FR-12 |
| `PATCH /api/v1/students/{id_number}` | Correct a student's name | 200 | 400, 404, 422 | FR-01, FR-09 |
| `GET /api/v1/reports/daily?from=2026-12-01&to=2026-12-07` | Daily counts per service: created, served, no-show, left | 200 | 400 | FR-16 |