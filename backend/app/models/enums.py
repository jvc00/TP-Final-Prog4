from enum import Enum


class RolPersonal(str, Enum):
    jefe = "jefe"
    personal = "personal"


class EstadoRol(str, Enum):
    borrador = "borrador"
    publicado = "publicado"
    cerrado = "cerrado"


class EstadoPermuta(str, Enum):
    propuesta = "propuesta"
    aceptada = "aceptada"
    ejecutada = "ejecutada"
    rechazada = "rechazada"
    cancelada = "cancelada"
