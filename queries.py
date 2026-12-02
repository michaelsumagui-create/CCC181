"""SQL queries for the queue, written with text() and named parameters."""
from sqlalchemy import text

from models import db

WAITING_LIST = text("""
    SELECT t.id,
           st.name       AS person,
           st.id_number  AS id_number,
           s.name        AS service,
           t.status,
           t.created_at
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
