
from datetime import datetime

from mcp.server.auth.provider import AccessToken
from backend.auth import get_user_from_token


class TwiggyTokenVerifier:

    async def verify_token(self, token: str) -> AccessToken | None:

        user = get_user_from_token(token)

        if user is None:
            return None

        expires_at = int(
            datetime.fromisoformat(
                user["expires_at"]
            ).timestamp()
        )

        return AccessToken(
            token=token,
            client_id=user["id"],
            scopes=[],
            expires_at=expires_at,
            resource="http://127.0.0.1:8000/mcp"
        )
