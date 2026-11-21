from fastapi import APIRouter

from app.core.auth import CurrentUserDep
from app.core.tokens import AuthUser

router = APIRouter(tags=["auth"])


@router.get("/me")
def read_me(user: CurrentUserDep) -> AuthUser:
    """Who the access token belongs to. Lets the app check its sign-in reaches the API."""
    return user
