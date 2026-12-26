
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from app.core.dependencies import get_db
from app.schemas.eval import EvalTokenRequest, EvalTokenResponse
from app.services.eval_service import create_eval_token


router = APIRouter(
    prefix="/eval",
    tags=["Evaluation"],
)


@router.post(
    "/token",
    response_model=EvalTokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def issue_eval_token(
    request: EvalTokenRequest,
    db: Session = Depends(get_db),
):
    try:
        return create_eval_token(db, request)

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error

    except SQLAlchemyError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not create evaluation token",
        ) from error
