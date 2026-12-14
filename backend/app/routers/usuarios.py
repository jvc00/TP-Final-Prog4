from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from ..database import get_session
from ..deps import requerir_admin
from ..errors import ApiError
from ..models import Usuario
from ..schemas.usuarios import UsuarioIn, UsuarioOut, UsuarioPatch
from ..security import hashear_password
from ..utiles import guardar

router = APIRouter(prefix="/usuarios", tags=["usuarios"])


@router.get("", response_model=list[UsuarioOut])
def listar(
    activo: bool | None = None,
    _: Usuario = Depends(requerir_admin),
    session: Session = Depends(get_session),
):
    consulta = select(Usuario).order_by(Usuario.nombre)
    if activo is not None:
        consulta = consulta.where(Usuario.activo == activo)
    return session.exec(consulta).all()


@router.post("", response_model=UsuarioOut, status_code=201)
def crear(
    datos: UsuarioIn,
    _: Usuario = Depends(requerir_admin),
    session: Session = Depends(get_session),
):
    usuario = Usuario(
        email=datos.email,
        nombre=datos.nombre.strip(),
        password_hash=hashear_password(datos.password),
        es_admin=datos.es_admin,
    )
    guardar(session, usuario, duplicado="Ya existe un usuario con ese email")
    return usuario


@router.patch("/{usuario_id}", response_model=UsuarioOut)
def modificar(
    usuario_id: int,
    datos: UsuarioPatch,
    admin: Usuario = Depends(requerir_admin),
    session: Session = Depends(get_session),
):
    usuario = session.get(Usuario, usuario_id)
    if usuario is None:
        raise ApiError(404, "NO_EXISTE", "El usuario no existe")

    cambios = datos.model_dump(exclude_unset=True)
    if usuario.id == admin.id and (
        cambios.get("activo") is False or cambios.get("es_admin") is False
    ):
        raise ApiError(
            409,
            "OPERACION_NO_PERMITIDA",
            "No podés desactivarte ni quitarte el rol de administrador a vos mismo",
        )
    if "password" in cambios:
        usuario.password_hash = hashear_password(cambios.pop("password"))
    if "nombre" in cambios:
        cambios["nombre"] = cambios["nombre"].strip()
    for campo, valor in cambios.items():
        if valor is not None:
            setattr(usuario, campo, valor)
    guardar(session, usuario)
    return usuario
