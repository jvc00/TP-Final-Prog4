"""Datos de prueba. Uso: python seed.py  (es seguro correrlo más de una vez)."""

from datetime import time

from sqlmodel import Session, select

from app.database import engine
from app.models import (
    CoberturaMinima,
    ParametroGeneral,
    Personal,
    Puesto,
    ReglaServicio,
    Servicio,
    TipoTurno,
    Usuario,
)
from app.security import hashear_password

PASSWORD = "relevo1234"


def crear_usuario(session: Session, email: str, nombre: str, es_admin: bool = False) -> Usuario:
    usuario = Usuario(
        email=email, nombre=nombre, password_hash=hashear_password(PASSWORD), es_admin=es_admin
    )
    session.add(usuario)
    session.flush()
    return usuario


def main() -> None:
    with Session(engine) as session:
        if session.exec(select(Usuario)).first():
            print("Ya hay datos cargados; no se hace nada.")
            return

        session.add(ParametroGeneral())

        servicio = Servicio(nombre="Guardia Central")
        session.add(servicio)
        session.flush()
        session.add(ReglaServicio(servicio_id=servicio.id))

        medico = Puesto(servicio_id=servicio.id, nombre="Médico")
        enfermeria = Puesto(servicio_id=servicio.id, nombre="Enfermería")
        session.add_all([medico, enfermeria])
        session.flush()

        dia = TipoTurno(
            servicio_id=servicio.id, nombre="Día", hora_inicio=time(8, 0), hora_fin=time(20, 0),
            color="#f59e0b",
        )
        noche = TipoTurno(
            servicio_id=servicio.id, nombre="Noche", hora_inicio=time(20, 0), hora_fin=time(8, 0),
            color="#6366f1",
        )
        session.add_all([dia, noche])
        session.flush()
        for turno in (dia, noche):
            session.add(CoberturaMinima(tipo_turno_id=turno.id, puesto_id=medico.id, cantidad=1))
            session.add(
                CoberturaMinima(tipo_turno_id=turno.id, puesto_id=enfermeria.id, cantidad=2)
            )

        crear_usuario(session, "admin@relevo.test", "Administración Relevo", es_admin=True)

        jefa = crear_usuario(session, "maria.gomez@relevo.test", "María Gómez")
        session.add(Personal(usuario_id=jefa.id, servicio_id=servicio.id, rol="jefe"))

        personal = [
            ("juan.perez@relevo.test", "Juan Pérez", medico),
            ("lucia.fernandez@relevo.test", "Lucía Fernández", medico),
            ("carlos.diaz@relevo.test", "Carlos Díaz", enfermeria),
            ("ana.sosa@relevo.test", "Ana Sosa", enfermeria),
            ("pablo.ruiz@relevo.test", "Pablo Ruiz", enfermeria),
        ]
        for email, nombre, puesto in personal:
            usuario = crear_usuario(session, email, nombre)
            session.add(
                Personal(
                    usuario_id=usuario.id, servicio_id=servicio.id, puesto_id=puesto.id,
                    rol="personal",
                )
            )

        session.commit()
        print(f"Datos de prueba cargados. Contraseña de todos los usuarios: {PASSWORD}")


if __name__ == "__main__":
    main()
