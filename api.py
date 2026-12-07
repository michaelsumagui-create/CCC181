import re

from flask import Blueprint, current_app, request, url_for
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import HTTPException

from models import Service, Student, Ticket, db
from queries import call_next, queue_position

api = Blueprint("api", __name__, url_prefix="/api/v1")


def problem(status, title, errors=None):
    """Every API error has the same shape: {"title": ..., "status": ..., "errors": {...}}."""
    body = {"title": title, "status": status}
    if errors:
        body["errors"] = errors
    return body, status


@api.errorhandler(HTTPException)
def http_error(e):
    return problem(e.code, e.name)


@api.app_errorhandler(404)
@api.app_errorhandler(405)
def routing_error(e):
    # A wrong URL or method never reaches the blueprint, so catch it app-wide
    # and answer in JSON only for API paths. Other pages keep Flask's HTML page.
    if request.path.startswith(api.url_prefix):
        return problem(e.code, e.name)
    return e


@api.errorhandler(Exception)
def server_error(e):
    db.session.rollback()
    current_app.logger.exception(e)
    return problem(500, "Something went wrong.")


def service_json(s):
    return {"id": s.id, "name": s.name}


def ticket_json(t):
    position, in_line = queue_position(t.id)
    return {
        "id": t.id,
        "status": t.status,
        "service_id": t.service_id,
        "service": t.service.name,
        "position": position,
        "in_line": in_line,
        "created_at": t.created_at.isoformat(),
        "called_at": t.called_at.isoformat() if t.called_at else None,
    }


@api.get("/services")
def list_services():
    stmt = db.select(Service).filter_by(active=True).order_by(Service.name)
    return [service_json(s) for s in db.session.scalars(stmt)]


STATUSES = {"waiting", "called", "served", "no-show", "left"}


@api.get("/tickets")
def list_tickets():
    status = request.args.get("status", "waiting")
    if status not in STATUSES:
        return problem(400, f"Unknown status '{status}'.")
    limit = min(max(request.args.get("limit", 20, type=int), 1), 100)
    offset = max(request.args.get("offset", 0, type=int), 0)
    base = db.select(Ticket).filter_by(status=status)
    service_id = request.args.get("service_id", type=int)
    if service_id:
        base = base.filter_by(service_id=service_id)
    total = db.session.scalar(db.select(func.count()).select_from(base.subquery()))
    items = db.session.scalars(
        base.order_by(Ticket.created_at, Ticket.id).limit(limit).offset(offset)).all()
    return {"items": [ticket_json(t) for t in items],
            "total": total, "limit": limit, "offset": offset}


@api.get("/tickets/<int:ticket_id>")
def get_ticket(ticket_id):
    return ticket_json(db.get_or_404(Ticket, ticket_id))


ID_NUMBER = re.compile(r"[0-9]{4}-[0-9]{4}")


def validate_name(name):
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
        return "Required, up to 100 characters."
    return None


def validate_ticket(data):
    errors = {}
    name_error = validate_name(data.get("name"))
    if name_error:
        errors["name"] = name_error
    id_number = data.get("id_number")
    if not isinstance(id_number, str) or not ID_NUMBER.fullmatch(id_number.strip()):
        errors["id_number"] = "Student ID in the form 2023-0001."
    sid = data.get("service_id")
    if not isinstance(sid, int) or isinstance(sid, bool):
        errors["service_id"] = "Required integer."
    else:
        s = db.session.get(Service, sid)
        if s is None or not s.active:
            errors["service_id"] = "No such service."
    return errors


@api.post("/tickets")
def create_ticket():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return problem(400, "Body must be a JSON object.")
    errors = validate_ticket(data)
    if errors:
        return problem(422, "Invalid ticket.", errors)

    id_number = data["id_number"].strip()
    name = data["name"].strip()
    student = db.session.scalar(db.select(Student).filter_by(id_number=id_number))
    if student is not None:
        # FR-09: one waiting or called ticket per student
        active = db.session.scalar(
            db.select(Ticket).where(Ticket.student_id == student.id,
                                    Ticket.status.in_(("waiting", "called"))))
        if active is not None:
            body, status = problem(409, f"This student already has ticket R-{active.id:03d}.")
            return body, status, {"Location": url_for("api.get_ticket", ticket_id=active.id)}
        student.name = name  # the latest name typed wins
    else:
        student = Student(id_number=id_number, name=name)

    t = Ticket(student=student, service_id=data["service_id"])
    db.session.add(t)
    try:
        db.session.commit()
    except IntegrityError:
        # Two requests at the same moment: the partial unique index stops the second one
        db.session.rollback()
        return problem(409, "This student is already in the queue.")
    return ticket_json(t), 201, {"Location": url_for("api.get_ticket", ticket_id=t.id)}


NEXT = {
    "waiting": {"called", "no-show", "left"},
    "called": {"served", "no-show", "waiting"},
}
FINISHED = {"served", "no-show", "left"}


@api.patch("/tickets/<int:ticket_id>")
def update_ticket(ticket_id):
    t = db.get_or_404(Ticket, ticket_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or "status" not in data:
        return problem(422, "Invalid change.", {"status": "Required."})
    new = data["status"]
    if new not in STATUSES:
        return problem(422, "Invalid change.", {"status": f"Must be one of {sorted(STATUSES)}."})
    if new not in NEXT.get(t.status, set()):
        return problem(409, f"Cannot go from {t.status} to {new}.")
    t.status = new
    if new == "called":
        t.called_at = func.now()
    elif new == "waiting":
        t.called_at = None  # put back in line
    if new in FINISHED:
        t.finished_at = func.now()
    db.session.commit()
    return ticket_json(t)


@api.delete("/tickets/<int:ticket_id>")
def delete_ticket(ticket_id):
    db.session.delete(db.get_or_404(Ticket, ticket_id))
    db.session.commit()
    return "", 204


@api.post("/services/<int:service_id>/call-next")
def api_call_next(service_id):
    db.get_or_404(Service, service_id)
    t = call_next(service_id)  # the same FOR UPDATE SKIP LOCKED query as the web page
    if t is None:
        return problem(409, "No one is waiting for this service.")
    return ticket_json(t)


def student_json(st):
    return {"id_number": st.id_number, "name": st.name}


@api.get("/students")
def list_students():
    limit = min(max(request.args.get("limit", 20, type=int), 1), 100)
    offset = max(request.args.get("offset", 0, type=int), 0)
    total = db.session.scalar(db.select(func.count()).select_from(Student))
    items = db.session.scalars(
        db.select(Student).order_by(Student.id_number).limit(limit).offset(offset)).all()
    return {"items": [student_json(st) for st in items],
            "total": total, "limit": limit, "offset": offset}


@api.get("/students/<id_number>/tickets")
def student_tickets(id_number):
    st = db.first_or_404(db.select(Student).filter_by(id_number=id_number))
    tickets = db.session.scalars(
        db.select(Ticket).filter_by(student_id=st.id)
        .order_by(Ticket.created_at.desc(), Ticket.id.desc()).limit(100)).all()
    return {"student": student_json(st), "items": [ticket_json(t) for t in tickets]}


@api.patch("/students/<id_number>")
def update_student(id_number):
    st = db.first_or_404(db.select(Student).filter_by(id_number=id_number))
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return problem(400, "Body must be a JSON object.")
    name_error = validate_name(data.get("name"))
    if name_error:
        return problem(422, "Invalid student.", {"name": name_error})
    st.name = data["name"].strip()
    db.session.commit()
    return student_json(st)