# RegisTrak API

Version 1. All paths start with `/api/v1`. Requests and responses are JSON, and keys are `snake_case`. Dates are ISO 8601 strings in UTC, for example `2026-12-07T11:00:12.345678+00:00`.

Local base URL: `http://127.0.0.1:5000`

The API has no login yet. Staff login comes in a later week, so run it only on your own computer.

## Endpoints

| Method and path | Purpose | Success | Errors | Requirement |
| --- | --- | --- | --- | --- |
| `GET /api/v1/services` | List active services | 200 | 405 | FR-01 |
| `GET /api/v1/tickets` | List tickets, filtered and paged | 200 | 400 | FR-04, FR-08, FR-12 |
| `POST /api/v1/tickets` | Join the queue | 201 | 400, 409, 422 | FR-01, FR-09 |
| `GET /api/v1/tickets/{id}` | One ticket with its position | 200 | 404 | FR-02 |
| `PATCH /api/v1/tickets/{id}` | Change status (call, serve, no-show, leave, put back) | 200 | 404, 409, 422 | FR-05, FR-06, FR-07 |
| `DELETE /api/v1/tickets/{id}` | Remove a mistaken ticket | 204 | 404 | FR-15 |
| `POST /api/v1/services/{id}/call-next` | Call the oldest waiting ticket for a service | 200 | 404, 409 | FR-05 |
| `GET /api/v1/students` | List students, paged | 200 | 405 | FR-09 |
| `GET /api/v1/students/{id_number}/tickets` | One student's ticket history | 200 | 404 | FR-09, FR-12 |
| `PATCH /api/v1/students/{id_number}` | Correct a student's name | 200 | 400, 404, 422 | FR-01, FR-09 |

## Errors

Every error has the same shape:

```json
{ "errors": { "field": "message" }, "status": 422, "title": "Invalid ticket." }
```

`errors` appears only when specific fields are wrong.

| Code | Meaning in RegisTrak |
| --- | --- |
| 400 | The request cannot be read: the body is not a JSON object, or a query parameter is invalid |
| 404 | The ticket, service, student or URL does not exist |
| 405 | The URL exists, but not with this method |
| 409 | Valid request, but it conflicts with the current state: the student already has an active ticket, the status change is not allowed, or no one is waiting |
| 422 | Valid JSON, but the values are wrong (each bad field is named in `errors`) |
| 500 | Something went wrong on the server (details are only in the server log) |

## Ticket object

| Field | Type | Notes |
| --- | --- | --- |
| `id` | integer | The ticket number (R-001 is `1`) |
| `status` | string | `waiting`, `called`, `served`, `no-show` or `left` |
| `service_id` | integer | |
| `service` | string | The service name |
| `position` | integer or null | Place in this service's line; `null` when not waiting |
| `in_line` | integer or null | Number waiting for this service; `null` when not waiting |
| `created_at` | string | When the student joined |
| `called_at` | string or null | When staff called the ticket |

---

### GET /api/v1/services

List the services that are switched on, sorted by name.

**200 OK**

```json
[
  { "id": 2, "name": "Certificate of Enrollment" },
  { "id": 3, "name": "Enrollment / Change of Subjects" },
  { "id": 1, "name": "Transcript of Records" }
]
```

**405 Method Not Allowed** · `POST /api/v1/services`

```json
{ "status": 405, "title": "Method Not Allowed" }
```

---

### GET /api/v1/tickets

List tickets, oldest first (`created_at`, then `id`).

**Query parameters**

| Name | Default | Notes |
| --- | --- | --- |
| `status` | `waiting` | One of the five statuses |
| `service_id` | all | Only this service |
| `limit` | 20 | 1 to 100 |
| `offset` | 0 | Rows to skip |

**200 OK** · `GET /api/v1/tickets?service_id=2&limit=1`

```json
{
  "items": [
    { "called_at": null, "created_at": "2026-12-07T11:00:12.345678+00:00", "id": 2,
      "in_line": 2, "position": 1, "service": "Certificate of Enrollment",
      "service_id": 2, "status": "waiting" }
  ],
  "limit": 1,
  "offset": 0,
  "total": 2
}
```

**400 Bad Request** · `GET /api/v1/tickets?status=nope`

```json
{ "status": 400, "title": "Unknown status 'nope'." }
```

---

### POST /api/v1/tickets

Join the queue. If the Student ID is new, the student is created; if it exists, the latest name wins.

**Body**

```json
{ "name": "Gon", "id_number": "2023-7001", "service_id": 2 }
```

| Field | Rules |
| --- | --- |
| `name` | Required, up to 100 characters |
| `id_number` | Required, in the form `2023-0001` |
| `service_id` | Required integer, an active service |

**201 Created** · `Location: /api/v1/tickets/8`

```json
{ "called_at": null, "created_at": "2026-12-07T17:05:41.118204+00:00", "id": 8,
  "in_line": 3, "position": 3, "service": "Certificate of Enrollment",
  "service_id": 2, "status": "waiting" }
```

**409 Conflict** (the student already has a waiting or called ticket, FR-09) · `Location: /api/v1/tickets/8`

```json
{ "status": 409, "title": "This student already has ticket R-008." }
```

**422 Unprocessable Entity**

```json
{
  "errors": {
    "id_number": "Student ID in the form 2023-0001.",
    "name": "Required, up to 100 characters.",
    "service_id": "No such service."
  },
  "status": 422,
  "title": "Invalid ticket."
}
```

**400 Bad Request** (the body is not JSON)

```json
{ "status": 400, "title": "Body must be a JSON object." }
```

---

### GET /api/v1/tickets/{id}

One ticket, with its place in line.

**200 OK** · `GET /api/v1/tickets/2`

```json
{ "called_at": null, "created_at": "2026-12-07T11:00:12.345678+00:00", "id": 2,
  "in_line": 2, "position": 1, "service": "Certificate of Enrollment",
  "service_id": 2, "status": "waiting" }
```

**404 Not Found** · `GET /api/v1/tickets/99999`

```json
{ "status": 404, "title": "Not Found" }
```

---

### PATCH /api/v1/tickets/{id}

Change a ticket's status. Only these changes are allowed; any other is **409**.

| From | To |
| --- | --- |
| `waiting` | `called`, `no-show`, `left` |
| `called` | `served`, `no-show`, `waiting` (put back in line) |

`called` sets `called_at`. `served`, `no-show` and `left` set `finished_at`.

**Body**

```json
{ "status": "called" }
```

**200 OK**

```json
{ "called_at": "2026-12-07T17:06:02.441903+00:00", "created_at": "2026-12-07T17:05:41.118204+00:00",
  "id": 8, "in_line": null, "position": null, "service": "Certificate of Enrollment",
  "service_id": 2, "status": "called" }
```

**409 Conflict** · `{ "status": "served" }` on a waiting ticket

```json
{ "status": 409, "title": "Cannot go from waiting to served." }
```

**422 Unprocessable Entity** · `{ "status": "nope" }`

```json
{
  "errors": { "status": "Must be one of ['called', 'left', 'no-show', 'served', 'waiting']." },
  "status": 422,
  "title": "Invalid change."
}
```

---

### DELETE /api/v1/tickets/{id}

Remove a ticket created by mistake (hard delete).

**204 No Content** · empty body

**404 Not Found** (already deleted)

```json
{ "status": 404, "title": "Not Found" }
```

---

### POST /api/v1/services/{id}/call-next

Call the oldest waiting ticket for one service. Uses `FOR UPDATE SKIP LOCKED`, so two staff calling at the same moment always get different tickets.

**200 OK** · `POST /api/v1/services/2/call-next`

```json
{ "called_at": "2026-12-07T17:08:15.902117+00:00", "created_at": "2026-12-07T11:00:12.345678+00:00",
  "id": 2, "in_line": null, "position": null, "service": "Certificate of Enrollment",
  "service_id": 2, "status": "called" }
```

**409 Conflict** (no one is waiting)

```json
{ "status": 409, "title": "No one is waiting for this service." }
```

**404 Not Found** · `POST /api/v1/services/999/call-next`

```json
{ "status": 404, "title": "Not Found" }
```

---

### GET /api/v1/students

List students, sorted by Student ID. Query parameters `limit` (default 20, at most 100) and `offset` (default 0).

**200 OK** · `GET /api/v1/students?limit=2`

```json
{
  "items": [
    { "id_number": "2023-1001", "name": "kel" },
    { "id_number": "2023-1002", "name": "kelwxy" }
  ],
  "limit": 2,
  "offset": 0,
  "total": 8
}
```

**405 Method Not Allowed** · `DELETE /api/v1/students`

```json
{ "status": 405, "title": "Method Not Allowed" }
```

---

### GET /api/v1/students/{id_number}/tickets

One student's tickets, newest first (at most 100).

**200 OK** · `GET /api/v1/students/2023-7001/tickets`

```json
{
  "items": [
    { "called_at": null, "created_at": "2026-12-07T17:05:41.118204+00:00", "id": 8,
      "in_line": 3, "position": 3, "service": "Certificate of Enrollment",
      "service_id": 2, "status": "waiting" }
  ],
  "student": { "id_number": "2023-7001", "name": "Gon" }
}
```

**404 Not Found** · `GET /api/v1/students/0000-0000/tickets`

```json
{ "status": 404, "title": "Not Found" }
```

---

### PATCH /api/v1/students/{id_number}

Correct a student's name.

**Body**

```json
{ "name": "Gon Freecss" }
```

**200 OK**

```json
{ "id_number": "2023-7001", "name": "Gon Freecss" }
```

**422 Unprocessable Entity** · `{ "name": "" }`

```json
{ "errors": { "name": "Required, up to 100 characters." }, "status": 422, "title": "Invalid student." }
```

## Testing

The Postman collection [`docs/week6/RegisTrak.postman_collection.json`](week6/RegisTrak.postman_collection.json) has a success and a failure request for every endpoint. Import it into Postman and run it with **Run collection**. It creates its own test data and deletes it at the end.