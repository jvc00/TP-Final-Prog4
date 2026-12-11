"""Importar todos los modelos acá para que SQLModel.metadata los conozca (Alembic y tests)."""

from .auditoria import Auditoria
from .enums import EstadoPermuta, EstadoRol, RolPersonal
from .indisponibilidades import Indisponibilidad
from .permutas import Permuta
from .reglas import Feriado, ParametroGeneral, ReglaServicio
from .roles import Asignacion, RolMensual
from .servicios import Personal, Puesto, Servicio
from .turnos import CoberturaMinima, TipoTurno
from .usuarios import Usuario

__all__ = [
    "Asignacion",
    "Auditoria",
    "CoberturaMinima",
    "EstadoPermuta",
    "EstadoRol",
    "Feriado",
    "Indisponibilidad",
    "ParametroGeneral",
    "Permuta",
    "Personal",
    "Puesto",
    "ReglaServicio",
    "RolMensual",
    "RolPersonal",
    "Servicio",
    "TipoTurno",
    "Usuario",
]
