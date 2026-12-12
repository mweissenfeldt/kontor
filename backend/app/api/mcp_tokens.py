"""Device tokens for the read-only MCP server (SPEC 7.7, decision 17.11.2026).

Only administrators (Verwalter) create tokens, one per device. The plain token is
shown once on creation; the database keeps only its hash.
"""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import AdminUser, DbSession
from app.models import ApiToken
from app.services import security

router = APIRouter(prefix="/api/mcp-tokens", tags=["mcp"])

TOKEN_PREFIX = "kontor_"


class TokenIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class TokenOut(BaseModel):
    id: uuid.UUID
    name: str
    created_at: datetime
    last_used_at: datetime | None


class TokenCreated(TokenOut):
    token: str  # plain token, only in this response


def _out(token: ApiToken) -> TokenOut:
    return TokenOut(
        id=token.id,
        name=token.name,
        created_at=token.created_at,
        last_used_at=token.last_used_at,
    )


@router.get("", response_model=list[TokenOut])
def list_tokens(admin: AdminUser, db: DbSession):
    tokens = db.scalars(
        select(ApiToken).where(ApiToken.user_id == admin.id).order_by(ApiToken.created_at)
    )
    return [_out(t) for t in tokens]


@router.post("", response_model=TokenCreated, status_code=status.HTTP_201_CREATED)
def create_token(data: TokenIn, admin: AdminUser, db: DbSession):
    plain = TOKEN_PREFIX + security.new_session_token()
    token = ApiToken(
        user_id=admin.id,
        name=data.name.strip(),
        token_hash=security.hash_token(plain),
        created_at=datetime.now(UTC),
    )
    db.add(token)
    db.commit()
    return TokenCreated(**_out(token).model_dump(), token=plain)


@router.delete("/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_token(token_id: uuid.UUID, admin: AdminUser, db: DbSession):
    token = db.get(ApiToken, token_id)
    if token is None or token.user_id != admin.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Zugang nicht gefunden")
    db.delete(token)
    db.commit()
