from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from ..database import get_session
from ..deps import usuario_actual
from ..errors import ApiError
from ..models import Personal, Puesto, Usuario
from ..schemas.personal import PersonalIn, PersonalOut, PersonalPatch
from ..utiles import guardar, servicio_para

router = APIRouter(tags=["personal"])


def _consulta():
    return (
        select(Personal, Usuario, Puesto)
        .join(Usuario, Usuario.id == Personal.usuario_id)
        .outerjoin(Puesto, Puesto.id == Personal.puesto_id)
    )


def _salida(personal: Personal, usuario: Usuario, puesto: Puesto | None) -> PersonalOut:
    return PersonalOut(
        id=personal.id,
        usuario_id=usuario.id,
        nombre=usuario.nombre,
        email=usuario.email,
        servicio_id=personal.servicio_id,
        puesto_id=personal.puesto_id,
        puesto_nombre=puesto.nombre if puesto else None,
        rol=personal.rol,
        activo=personal.activo,
    )


def _leer(session: Session, personal_id: int) -> PersonalOut:
    fila = session.exec(_consulta().where(Personal.id == personal_id)).one()
    return _salida(*fila)


def _validar_puesto_y_rol(session: Session, servicio_id: int, puesto_id: int | None, rol: str):
    if puesto_id is not None:
        puesto = session.get(Puesto, puesto_id)
        if puesto is None or puesto.servicio_id != servicio_id:
            raise ApiError(422, "DATOS_INVALIDOS", "El puesto no pertenece a este servicio")
    if rol == "personal" and puesto_id is None:
        raise ApiError(422, "DATOS_INVALIDOS", "El personal necesita un puesto")


@router.get("/servicios/{servicio_id}/personal", response_model=list[PersonalOut])
def listar_personal(
    servicio_id: int,
    rol: str | None = None,
    puesto_id: int | None = None,
    activo: bool | None = None,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    servicio_para(session, usuario, servicio_id, roles=("jefe",))
    consulta = _consulta().where(Personal.servicio_id == servicio_id).order_by(Usuario.nombre)
    if rol is not None:
        consulta = consulta.where(Personal.rol == rol)
    if puesto_id is not None:
        consulta = consulta.where(Personal.puesto_id == puesto_id)
    if activo is not None:
        consulta = consulta.where(Personal.activo == activo)
    return [_salida(*fila) for fila in session.exec(consulta).all()]


@router.post("/servicios/{servicio_id}/personal", response_model=PersonalOut, status_code=201)
def agregar_personal(
    servicio_id: int,
    datos: PersonalIn,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    servicio_para(session, usuario, servicio_id, roles=("jefe",))

    if datos.usuario_id is not None:
        persona = session.get(Usuario, datos.usuario_id)
    else:
        persona = session.exec(select(Usuario).where(Usuario.email == datos.email)).first()
    if persona is None:
        raise ApiError(404, "NO_EXISTE", "No existe ese usuario. Pedile al administrador que lo cree")
    if not persona.activo:
        raise ApiError(409, "USUARIO_INACTIVO", "El usuario está inactivo")

    _validar_puesto_y_rol(session, servicio_id, datos.puesto_id, datos.rol)

    existente = session.exec(
        select(Personal).where(
            Personal.usuario_id == persona.id, Personal.servicio_id == servicio_id
        )
    ).first()
    if existente:
        raise ApiError(
            409,
            "DUPLICADO",
            "Esa persona ya está cargada en este servicio. Si está inactiva, reactivala",
        )

    nuevo = Personal(
        usuario_id=persona.id, servicio_id=servicio_id, puesto_id=datos.puesto_id, rol=datos.rol
    )
    guardar(session, nuevo, duplicado="Esa persona ya está cargada en este servicio")
    return _leer(session, nuevo.id)


@router.patch("/personal/{personal_id}", response_model=PersonalOut)
def modificar_personal(
    personal_id: int,
    datos: PersonalPatch,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    personal = session.get(Personal, personal_id)
    if personal is None:
        raise ApiError(404, "NO_EXISTE", "No existe esa persona en el servicio")
    servicio_para(session, usuario, personal.servicio_id, roles=("jefe",))

    cambios = datos.model_dump(exclude_unset=True)
    nuevo_puesto = cambios.get("puesto_id", personal.puesto_id)
    nuevo_rol = cambios.get("rol") or personal.rol
    _validar_puesto_y_rol(session, personal.servicio_id, nuevo_puesto, nuevo_rol)

    personal.puesto_id = nuevo_puesto
    personal.rol = nuevo_rol
    if cambios.get("activo") is not None:
        personal.activo = cambios["activo"]
    guardar(session, personal)
    return _leer(session, personal.id)
