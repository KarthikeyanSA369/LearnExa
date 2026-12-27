from typing import Optional, Tuple
from passlib.context import CryptContext

from database.db import get_session
from database.models import User
from database.repository import Repository

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def register_user(name: str, email: str, password: str) -> Tuple[Optional[dict], str]:
    name = name.strip()
    email = email.strip().lower()
    if len(name) < 2:
        return None, "Name must be at least 2 characters."
    if "@" not in email:
        return None, "Please enter a valid email address."
    if len(password) < 8:
        return None, "Password must be at least 8 characters."

    with get_session() as db:
        repo = Repository(db)
        if repo.get_user_by_email(email):
            return None, "An account with this email already exists."

        user = User(
            name=name,
            email=email,
            hashed_password=pwd_context.hash(password),
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return _to_user_dict(user), "Account created successfully."


def authenticate_user(email: str, password: str) -> Tuple[Optional[dict], str]:
    email = email.strip().lower()
    if not email or not password:
        return None, "Email and password are required."

    with get_session() as db:
        repo = Repository(db)
        user = repo.get_user_by_email(email)
        if not user or not pwd_context.verify(password, user.hashed_password):
            return None, "Invalid email or password."
        return _to_user_dict(user), f"Welcome back, {user.name}!"


def update_user_preferences(
    user_id: str, name: str, preferred_language: str, default_answer_mode: str
) -> Tuple[Optional[dict], str]:
    with get_session() as db:
        repo = Repository(db)
        user = repo.get_user_by_id(user_id)
        if not user:
            return None, "User not found."
        if name.strip():
            user.name = name.strip()
        user.preferred_language = preferred_language
        user.default_answer_mode = default_answer_mode
        db.commit()
        db.refresh(user)
        return _to_user_dict(user), "Preferences saved."


def _to_user_dict(user: User) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "preferred_language": user.preferred_language,
        "default_answer_mode": user.default_answer_mode,
    }
