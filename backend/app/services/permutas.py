"""Reglas y estados de las permutas. Cada paso vuelve a validar todo.

Una permuta es un intercambio: la persona A entrega su guardia (origen) y recibe la de
la persona B (destino). Condiciones:
- mismo servicio y mismo puesto, personas distintas;
- los dos roles publicados (no borrador ni cerrado) y las dos guardias en el futuro;
- el resultado no viola las reglas para ninguna de las dos personas.
"""

from dataclasses import dataclass

from sqlmodel import Session, select

from ..errors import ApiError
from ..models import Asignacion, EstadoPermuta, EstadoRol, Permuta, Personal, RolMensual, Usuario
from . import reloj
from .asignaciones import validar_asignacion
from .validador import INDISPONIBLE, Infraccion

ACTIVAS = (EstadoPermuta.propuesta.value, EstadoPermuta.aceptada.value)


@dataclass
class Contexto:
    permuta: Permuta
    origen: Asignacion
    destino: Asignacion
    p_origen: Personal  # la persona que propuso
    p_destino: Personal  # la persona que recibe la propuesta
    rol_origen: RolMensual
    rol_destino: RolMensual

    @property
    def servicio_id(self) -> int:
        return self.rol_origen.servicio_id

    def participantes(self) -> tuple[int, int]:
        return self.p_origen.usuario_id, self.p_destino.usuario_id


def cargar(session: Session, permuta: Permuta, bloquear: bool = False) -> Contexto:
    """Carga la permuta con sus guardias. Con `bloquear`, las filas se bloquean hasta el commit."""
    consulta = select(Asignacion).where(
        Asignacion.id.in_([permuta.asignacion_origen_id, permuta.asignacion_destino_id])
    )
    if bloquear:
        consulta = consulta.with_for_update()
    por_id = {a.id: a for a in session.exec(consulta).all()}
    origen = por_id[permuta.asignacion_origen_id]
    destino = por_id[permuta.asignacion_destino_id]
    return Contexto(
        permuta=permuta,
        origen=origen,
        destino=destino,
        p_origen=session.get(Personal, permuta.personal_origen_id),
        p_destino=session.get(Personal, permuta.personal_destino_id),
        rol_origen=session.get(RolMensual, origen.rol_id),
        rol_destino=session.get(RolMensual, destino.rol_id),
    )


def es_jefe_o_admin(session: Session, usuario: Usuario, servicio_id: int) -> bool:
    if usuario.es_admin:
        return True
    return (
        session.exec(
            select(Personal.id).where(
                Personal.usuario_id == usuario.id,
                Personal.servicio_id == servicio_id,
                Personal.rol == "jefe",
                Personal.activo == True,  # noqa: E712
            )
        ).first()
        is not None
    )


# --- condiciones -------------------------------------------------------------


def exigir_condiciones(
    origen: Asignacion,
    destino: Asignacion,
    p_origen: Personal,
    p_destino: Personal,
    rol_origen: RolMensual,
    rol_destino: RolMensual,
) -> None:
    if p_origen.id == p_destino.id:
        raise ApiError(422, "DATOS_INVALIDOS", "Las dos guardias son de la misma persona")
    if not p_origen.activo or not p_destino.activo:
        raise ApiError(409, "PERSONAL_INACTIVO", "Una de las personas está inactiva en el servicio")
    if rol_origen.servicio_id != rol_destino.servicio_id:
        raise ApiError(422, "DATOS_INVALIDOS", "Solo se puede permutar entre guardias del mismo servicio")
    if p_origen.puesto_id is None or p_origen.puesto_id != p_destino.puesto_id:
        raise ApiError(422, "DATOS_INVALIDOS", "Solo se puede permutar entre personas del mismo puesto")
    if origen.inicio == destino.inicio:
        raise ApiError(
            422, "DATOS_INVALIDOS", "Las dos guardias empiezan en el mismo momento: no hay nada que permutar"
        )
    for rol in (rol_origen, rol_destino):
        if rol.estado == EstadoRol.cerrado.value:
            raise ApiError(409, "ROL_CERRADO", "Uno de los roles está cerrado y no se puede modificar")
        if rol.estado != EstadoRol.publicado.value:
            raise ApiError(409, "ROL_NO_PUBLICADO", "Solo se permutan guardias de roles publicados")
    ahora = reloj.ahora()
    if origen.inicio <= ahora or destino.inicio <= ahora:
        raise ApiError(409, "GUARDIA_PASADA", "Una de las guardias ya empezó o ya pasó")


def infracciones_del_intercambio(
    session: Session, origen: Asignacion, destino: Asignacion, p_origen: Personal, p_destino: Personal
) -> list[Infraccion]:
    """Infracciones que tendría cada persona después del intercambio."""
    de_a = validar_asignacion(
        session, p_origen, destino.inicio, destino.fin, excluir_ids=frozenset({origen.id})
    )
    de_b = validar_asignacion(
        session, p_destino, origen.inicio, origen.fin, excluir_ids=frozenset({destino.id})
    )
    return de_a + de_b


def exigir_intercambio_valido(
    session: Session, origen: Asignacion, destino: Asignacion, p_origen: Personal, p_destino: Personal
) -> None:
    infracciones = infracciones_del_intercambio(session, origen, destino, p_origen, p_destino)
    if not infracciones:
        return
    detalle = [i.a_dict() for i in infracciones]
    if any(i.regla == INDISPONIBLE for i in infracciones):
        raise ApiError(409, "INDISPONIBLE", "Una de las personas está indisponible en esa fecha", detalle)
    raise ApiError(422, "REGLAS", "El intercambio no cumple las reglas del servicio", detalle)


def revalidar(session: Session, contexto: Contexto) -> None:
    """Se llama en cada paso: el rol pudo haber cambiado desde la propuesta."""
    if (
        contexto.origen.personal_id != contexto.permuta.personal_origen_id
        or contexto.destino.personal_id != contexto.permuta.personal_destino_id
    ):
        raise ApiError(409, "CAMBIO_EN_EL_ROL", "Alguna de las guardias cambió de persona: la permuta ya no es válida")
    exigir_condiciones(
        contexto.origen, contexto.destino, contexto.p_origen, contexto.p_destino,
        contexto.rol_origen, contexto.rol_destino,
    )
    exigir_intercambio_valido(session, contexto.origen, contexto.destino, contexto.p_origen, contexto.p_destino)


# --- acciones disponibles según quién consulta -------------------------------


def acciones_para(session: Session, usuario: Usuario, contexto: Contexto) -> list[str]:
    estado = contexto.permuta.estado
    es_proponente = usuario.id == contexto.p_origen.usuario_id
    es_destinatario = usuario.id == contexto.p_destino.usuario_id
    decide = (
        es_jefe_o_admin(session, usuario, contexto.servicio_id)
        and usuario.id not in contexto.participantes()
    )
    acciones: list[str] = []
    if estado == EstadoPermuta.propuesta.value:
        if es_destinatario:
            acciones += ["aceptar", "rechazar"]
        elif decide:
            acciones.append("rechazar")
        if es_proponente:
            acciones.append("cancelar")
    elif estado == EstadoPermuta.aceptada.value:
        if decide:
            acciones += ["aprobar", "rechazar"]
        if es_proponente:
            acciones.append("cancelar")
    return acciones
