
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.core.auth import get_current_user
from app.core.database import SessionLocal
from app.core.security import hash_access_token
from app.models.auth_token import AuthToken
from app.models.user import User


def check_authentication():
    db = SessionLocal()

    try:
        # Create a temporary test user.
        user = User(
            city="Bengaluru",
            diet="veg",
            allergens=[],
            is_eval_user=True,
        )
        db.add(user)
        db.flush()

        # Test 1: Valid token.
        valid_token = secrets.token_urlsafe(32)

        valid_record = AuthToken(
            user_id=user.id,
            token_hash=hash_access_token(valid_token),
            expires_at=datetime.now(timezone.utc)
            + timedelta(minutes=10),
        )
        db.add(valid_record)
        db.flush()

        credentials = HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials=valid_token,
        )

        authenticated_user = get_current_user(credentials, db)

        assert authenticated_user.id == user.id
        print("PASS: Valid token authenticates the user")

        # Test 2: Invalid token.
        invalid_credentials = HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials="invalid-test-token",
        )

        try:
            get_current_user(invalid_credentials, db)
            raise AssertionError("Invalid token was accepted")
        except HTTPException as error:
            assert error.status_code == 401
            print("PASS: Invalid token rejected with HTTP 401")

        # Test 3: Expired token.
        expired_token = secrets.token_urlsafe(32)

        expired_record = AuthToken(
            user_id=user.id,
            token_hash=hash_access_token(expired_token),
            expires_at=datetime.now(timezone.utc)
            - timedelta(minutes=10),
        )
        db.add(expired_record)
        db.flush()

        expired_credentials = HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials=expired_token,
        )

        try:
            get_current_user(expired_credentials, db)
            raise AssertionError("Expired token was accepted")
        except HTTPException as error:
            assert error.status_code == 401
            print("PASS: Expired token rejected with HTTP 401")

    finally:
        db.rollback()
        db.close()

    print("All authentication tests passed.")


if __name__ == "__main__":
    check_authentication()
