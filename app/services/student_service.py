"""Student roster use cases (list, upsert, import, favorites)."""

from sqlalchemy.orm import Session

from app.models.student import Student
from app.schemas.student import StudentCreate, StudentImportResponse, StudentUpdate


def list_students(
    db: Session, owner_id: str, *, search: str | None = None, favorites_only: bool = False
) -> list[Student]:
    query = db.query(Student).filter(Student.owner_id == owner_id)
    if favorites_only:
        query = query.filter(Student.is_favorite.is_(True))
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            Student.full_name.ilike(term)
            | Student.email.ilike(term)
            | Student.class_name.ilike(term)
        )
    return query.order_by(Student.is_favorite.desc(), Student.full_name.asc()).all()


def create_student(db: Session, owner_id: str, payload: StudentCreate) -> Student:
    student = Student(
        owner_id=owner_id,
        full_name=payload.full_name.strip(),
        email=payload.email.strip().lower(),
        class_name=(payload.class_name or "").strip() or None,
    )
    db.add(student)
    db.commit()
    db.refresh(student)
    return student


def update_student(db: Session, student: Student, payload: StudentUpdate) -> Student:
    if payload.full_name is not None:
        student.full_name = payload.full_name.strip()
    if payload.email is not None:
        student.email = payload.email.strip().lower()
    if payload.class_name is not None:
        student.class_name = payload.class_name.strip() or None
    if payload.is_favorite is not None:
        student.is_favorite = payload.is_favorite
    db.commit()
    db.refresh(student)
    return student


def import_students(
    db: Session, owner_id: str, items: list[StudentCreate]
) -> StudentImportResponse:
    existing = {
        student.email: student
        for student in db.query(Student).filter(Student.owner_id == owner_id).all()
    }
    seen: set[str] = set()
    created = updated = skipped = 0
    touched: list[Student] = []

    for item in items:
        email = item.email.strip().lower()
        if not email or email in seen:
            skipped += 1
            continue
        seen.add(email)
        name = item.full_name.strip() or email.split("@")[0]
        class_name = (item.class_name or "").strip() or None
        current = existing.get(email)
        if current is None:
            student = Student(
                owner_id=owner_id,
                full_name=name,
                email=email,
                class_name=class_name,
            )
            db.add(student)
            existing[email] = student
            touched.append(student)
            created += 1
        else:
            changed = False
            if name and name != current.full_name:
                current.full_name = name
                changed = True
            if class_name is not None and class_name != current.class_name:
                current.class_name = class_name
                changed = True
            if changed:
                updated += 1
                touched.append(current)
            else:
                skipped += 1

    db.commit()
    for student in touched:
        db.refresh(student)
    return StudentImportResponse(
        created=created,
        updated=updated,
        skipped=skipped,
        students=[student for student in existing.values()],
    )
