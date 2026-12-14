from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from .config import settings

ALGORITMO = "HS256"


def hashear_password(password: str) -> str:
    return bcrypt.hashpw(
        password.encode(), bcrypt.gensalt(rounds=settings.bcrypt_rounds)
    ).decode()


def verificar_password(password: str, hasheada: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hasheada.encode())
    except ValueError:
        return False


def crear_token(usuario_id: int) -> str:
    vence = datetime.now(timezone.utc) + timedelta(minutes=settings.token_minutos)
    return jwt.encode(
        {"sub": str(usuario_id), "exp": vence}, settings.secret_key, algorithm=ALGORITMO
    )


def leer_token(token: str) -> int | None:
    """Devuelve el id del usuario, o None si el token es inválido o venció."""
    try:
        datos = jwt.decode(token, settings.secret_key, algorithms=[ALGORITMO])
        return int(datos["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
