"""SQL queries for the queue, written with text() and named parameters."""
from sqlalchemy import text

from models import Ticket, db

WAITING_LIST = text("""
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
    ORDER BY t.created_at, t.id
""")

# Completed list: served, no-show and left tickets, newest first
COMPLETED_LIST = text("""
    SELECT t.id,
           st.name AS person,
           s.name  AS service,
           t.status
    FROM tickets t
    JOIN students st ON st.id = t.student_id
    JOIN services s  ON s.id  = t.service_id
    WHERE t.status IN ('served', 'no-show', 'left')
      AND (CAST(:service_id AS integer) IS NULL OR t.service_id = :service_id)
    ORDER BY t.id DESC
""")


def waiting_list(service_id=None):
    return db.session.execute(WAITING_LIST, {"service_id": service_id}).mappings().all()


def completed_list(service_id=None):
    return db.session.execute(COMPLETED_LIST, {"service_id": service_id}).mappings().all()


# Position in line: number each service's waiting tickets, then pick one
POSITION = text("""
    WITH line AS (
        SELECT id,
               ROW_NUMBER() OVER (PARTITION BY service_id ORDER BY created_at, id) AS position,
               COUNT(*)     OVER (PARTITION BY service_id)                         AS in_line
        FROM tickets
        WHERE status = 'waiting'
    )
    SELECT position, in_line FROM line WHERE id = :ticket_id
""")


def queue_position(ticket_id):
    """Return (position, in_line) for a waiting ticket, or (None, None) if it is not waiting."""
    row = db.session.execute(POSITION, {"ticket_id": ticket_id}).first()
    return (row.position, row.in_line) if row else (None, None)


# ---------------------------------------------------------------------------
# Reports (staff)
# ---------------------------------------------------------------------------

# Last 7 days: one row per Philippine date, several counts in one pass
DAILY_SUMMARY = text("""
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
    LIMIT 7
""")


def daily_summary():
    return db.session.execute(DAILY_SUMMARY).mappings().all()


# Today by service: every service, even with no tickets today (LEFT JOIN)
SERVICES_TODAY = text("""
    SELECT s.name,
           COUNT(t.id) AS tickets,
           AVG(t.called_at - t.created_at) AS avg_wait
    FROM services s
    LEFT JOIN tickets t
           ON t.service_id = s.id
          AND (t.created_at AT TIME ZONE 'Asia/Manila')::date
              = (now() AT TIME ZONE 'Asia/Manila')::date
    GROUP BY s.name
    ORDER BY tickets DESC, s.name
""")


def services_today():
    return db.session.execute(SERVICES_TODAY).mappings().all()


# Killua's report: students who left before being served, per service, per day
# (last 7 days, only days and services where someone left)
LEFT_BEFORE_SERVED = text("""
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
    ORDER BY day DESC, left_queue DESC, service
""")


def left_before_served():
    return db.session.execute(LEFT_BEFORE_SERVED).mappings().all()

# Call next safely (row lock)
def call_next(service_id):
    """Call the oldest waiting ticket for a service. Two staff can never get the same one."""
    stmt = (db.select(Ticket)
            .filter_by(service_id=service_id, status="waiting")
            .order_by(Ticket.created_at, Ticket.id)
            .limit(1)
            .with_for_update(skip_locked=True))
    t = db.session.scalars(stmt).first()
    if t is None:
        return None
    t.status = "called"
    t.called_at = db.func.now()
    db.session.commit()
    return t
