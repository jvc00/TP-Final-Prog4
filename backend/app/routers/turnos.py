from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from ..database import get_session
from ..deps import usuario_actual
from ..errors import ApiError
from ..models import CoberturaMinima, Puesto, TipoTurno, Usuario
from ..schemas.turnos import CoberturaIn, CoberturaOut, TipoTurnoIn, TipoTurnoOut, TipoTurnoPatch
from ..utiles import servicio_para

router = APIRouter(tags=["turnos"])


def _salidas(session: Session, turnos: list[TipoTurno]) -> list[TipoTurnoOut]:
    ids = [t.id for t in turnos]
    por_turno: dict[int, list[CoberturaOut]] = {i: [] for i in ids}
    if ids:
        filas = session.exec(
            select(CoberturaMinima)
            .where(CoberturaMinima.tipo_turno_id.in_(ids))
            .order_by(CoberturaMinima.puesto_id)
        ).all()
        for fila in filas:
            por_turno[fila.tipo_turno_id].append(
                CoberturaOut(puesto_id=fila.puesto_id, cantidad=fila.cantidad)
            )
    return [
        TipoTurnoOut(
            id=t.id,
            servicio_id=t.servicio_id,
            nombre=t.nombre,
            hora_inicio=t.hora_inicio,
            hora_fin=t.hora_fin,
            color=t.color,
            activo=t.activo,
            cobertura=por_turno[t.id],
        )
        for t in turnos
    ]


def _validar_cobertura(session: Session, servicio_id: int, cobertura: list[CoberturaIn]) -> None:
    puestos = [c.puesto_id for c in cobertura]
    if len(set(puestos)) != len(puestos):
        raise ApiError(422, "DATOS_INVALIDOS", "Hay un puesto repetido en la cobertura mínima")
    for puesto_id in puestos:
        puesto = session.get(Puesto, puesto_id)
        if puesto is None or puesto.servicio_id != servicio_id:
            raise ApiError(
                422, "DATOS_INVALIDOS", f"El puesto {puesto_id} no pertenece a este servicio"
            )


@router.get("/servicios/{servicio_id}/tipos-turno", response_model=list[TipoTurnoOut])
def listar_turnos(
    servicio_id: int,
    activo: bool | None = None,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    servicio_para(session, usuario, servicio_id, roles=("jefe",))
    consulta = (
        select(TipoTurno).where(TipoTurno.servicio_id == servicio_id).order_by(TipoTurno.hora_inicio)
    )
    if activo is not None:
        consulta = consulta.where(TipoTurno.activo == activo)
    return _salidas(session, list(session.exec(consulta).all()))


@router.post("/servicios/{servicio_id}/tipos-turno", response_model=TipoTurnoOut, status_code=201)
def crear_turno(
    servicio_id: int,
    datos: TipoTurnoIn,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    servicio_para(session, usuario, servicio_id, roles=("jefe",))
    _validar_cobertura(session, servicio_id, datos.cobertura)

    turno = TipoTurno(
        servicio_id=servicio_id,
        nombre=datos.nombre.strip(),
        hora_inicio=datos.hora_inicio,
        hora_fin=datos.hora_fin,
        color=datos.color,
    )
    session.add(turno)
    session.flush()
    for item in datos.cobertura:
        session.add(
            CoberturaMinima(tipo_turno_id=turno.id, puesto_id=item.puesto_id, cantidad=item.cantidad)
        )
    session.commit()
    session.refresh(turno)
    return _salidas(session, [turno])[0]


@router.patch("/tipos-turno/{tipo_turno_id}", response_model=TipoTurnoOut)
def modificar_turno(
    tipo_turno_id: int,
    datos: TipoTurnoPatch,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    turno = session.get(TipoTurno, tipo_turno_id)
    if turno is None:
        raise ApiError(404, "NO_EXISTE", "El tipo de turno no existe")
    servicio_para(session, usuario, turno.servicio_id, roles=("jefe",))

    cambios = datos.model_dump(exclude_unset=True)
    cobertura = datos.cobertura if "cobertura" in cambios else None
    if cobertura is not None:
        _validar_cobertura(session, turno.servicio_id, cobertura)

    for campo in ("nombre", "hora_inicio", "hora_fin", "color", "activo"):
        if cambios.get(campo) is not None:
            valor = cambios[campo].strip() if campo == "nombre" else cambios[campo]
            setattr(turno, campo, valor)
    session.add(turno)

    if cobertura is not None:
        viejas = session.exec(
            select(CoberturaMinima).where(CoberturaMinima.tipo_turno_id == turno.id)
        ).all()
        for vieja in viejas:
            session.delete(vieja)
        session.flush()
        for item in cobertura:
            session.add(
                CoberturaMinima(
                    tipo_turno_id=turno.id, puesto_id=item.puesto_id, cantidad=item.cantidad
                )
            )
    session.commit()
    session.refresh(turno)
    return _salidas(session, [turno])[0]
