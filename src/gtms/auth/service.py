from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from gtms.audit.models import record
from gtms.auth.models import OWNER_ROLE, Role, User, UserRole
from gtms.auth.security import MIN_PASSWORD_LENGTH, hash_password, verify_password


class AuthError(ValueError):
    pass


def normalize_email(email: str) -> str:
    return email.strip().lower()


def create_owner(db: Session, *, email: str, name: str, password: str) -> User:
    """Create a user with the owner role. The caller commits."""
    email = normalize_email(email)
    if len(password) < MIN_PASSWORD_LENGTH:
        raise AuthError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    if db.scalar(select(User).where(User.email == email)):
        raise AuthError(f"A user with email {email} already exists.")

    role = db.scalar(select(Role).where(Role.name == OWNER_ROLE))
    if role is None:
        role = Role(name=OWNER_ROLE, description="Full access to every module")
        db.add(role)

    user = User(email=email, name=name.strip(), password_hash=hash_password(password))
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    record(db, "user.created", entity_type="user", entity_id=user.id, details={"role": OWNER_ROLE})
    return user


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.email == normalize_email(email)))
    if user is None or not user.is_active:
        # Hash anyway so response time doesn't reveal whether the email exists.
        hash_password(password)
        return None
    if not verify_password(password, user.password_hash):
        return None
    user.last_login_at = datetime.now(UTC)
    return user


def is_owner(db: Session, user: User) -> bool:
    return bool(
        db.scalar(
            select(func.count())
            .select_from(UserRole)
            .join(Role, Role.id == UserRole.role_id)
            .where(UserRole.user_id == user.id, Role.name == OWNER_ROLE)
        )
    )
