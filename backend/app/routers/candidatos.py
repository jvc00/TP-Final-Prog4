from datetime import date

from fastapi import APIRouter, Depends
from sqlmodel import Session

from ..database import get_session
from ..deps import usuario_actual
from ..errors import ApiError
from ..models import Puesto, TipoTurno, Usuario
from ..schemas.permutas import CandidatoOut
from ..services.candidatos import candidatos_para
from ..utiles import servicio_para
from .roles import rol_o_404

router = APIRouter(tags=["candidatos"])


@router.get("/roles/{rol_id}/candidatos", response_model=list[CandidatoOut])
def candidatos(
    rol_id: int,
    fecha: date,
    tipo_turno_id: int,
    puesto_id: int | None = None,
    incluir_no_aptos: bool = False,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    """Quiénes pueden cubrir esa guardia sin violar reglas, ordenados por menos horas en el mes.

    Con `incluir_no_aptos=true` también se devuelven los que no pueden, con el motivo.
    """
    rol = rol_o_404(session, rol_id)
    servicio_para(session, usuario, rol.servicio_id, roles=("jefe",))
    if (fecha.year, fecha.month) != (rol.anio, rol.mes):
        raise ApiError(422, "DATOS_INVALIDOS", f"La fecha no pertenece al rol de {rol.mes:02d}/{rol.anio}")
    turno = session.get(TipoTurno, tipo_turno_id)
    if turno is None or turno.servicio_id != rol.servicio_id:
        raise ApiError(422, "DATOS_INVALIDOS", "El tipo de turno no pertenece a este servicio")
    if puesto_id is not None:
        puesto = session.get(Puesto, puesto_id)
        if puesto is None or puesto.servicio_id != rol.servicio_id:
            raise ApiError(422, "DATOS_INVALIDOS", "El puesto no pertenece a este servicio")
    return candidatos_para(session, rol, fecha, turno, puesto_id, incluir_no_aptos)
