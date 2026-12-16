from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from ..database import get_session
from ..deps import usuario_actual
from ..errors import ApiError
from ..models import Personal, Servicio, Usuario
from ..schemas.auth import LoginIn, MembresiaOut, MeOut, TokenOut
from ..security import crear_token, verificar_password

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut)
def login(datos: LoginIn, session: Session = Depends(get_session)):
    usuario = session.exec(
        select(Usuario).where(Usuario.email == datos.email.strip().lower())
    ).first()
    if (
        usuario is None
        or not usuario.activo
        or not verificar_password(datos.password, usuario.password_hash)
    ):
        raise ApiError(401, "CREDENCIALES_INVALIDAS", "Email o contraseña incorrectos")
    return TokenOut(access_token=crear_token(usuario.id))


@router.get("/me", response_model=MeOut)
def me(usuario: Usuario = Depends(usuario_actual), session: Session = Depends(get_session)):
    filas = session.exec(
        select(Personal, Servicio)
        .join(Servicio, Servicio.id == Personal.servicio_id)
        .where(
            Personal.usuario_id == usuario.id,
            Personal.activo == True,  # noqa: E712
            Servicio.activo == True,  # noqa: E712
        )
    ).all()
    return MeOut(
        id=usuario.id,
        email=usuario.email,
        nombre=usuario.nombre,
        es_admin=usuario.es_admin,
        servicios=[
            MembresiaOut(
                personal_id=personal.id,
                servicio_id=servicio.id,
                servicio_nombre=servicio.nombre,
                rol=personal.rol,
                puesto_id=personal.puesto_id,
            )
            for personal, servicio in filas
        ],
    )
