# Relevo: back

FastAPI + SQLModel + PostgreSQL. El contrato de la API está en el documento "Relevo: modelo de datos y contrato de la API".

## Primera vez

```bash
docker compose up -d                 # PostgreSQL en el puerto 5432
python -m venv .venv
source .venv/bin/activate            # en Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                 # en Windows: copy .env.example .env

alembic revision --autogenerate -m "inicial"   # crea la migración (una sola vez)
alembic upgrade head                 # crea las tablas
python seed.py                       # carga datos de prueba
uvicorn app.main:app --reload
```

- API: http://localhost:8000/api/v1 · documentación interactiva: http://localhost:8000/docs
- La migración inicial se sube al repositorio para que los dos tengan las mismas tablas.
- Cuando cambie un modelo: `alembic revision --autogenerate -m "lo que cambió"` y `alembic upgrade head`.

## Usuarios de prueba

Contraseña de todos: `relevo1234`

| Email | Rol |
|---|---|
| admin@relevo.test | Administrador |
| maria.gomez@relevo.test | Jefa de Guardia Central |
| juan.perez@relevo.test | Personal (Médico) |
| lucia.fernandez@relevo.test | Personal (Médico) |
| carlos.diaz@relevo.test | Personal (Enfermería) |
| ana.sosa@relevo.test | Personal (Enfermería) |
| pablo.ruiz@relevo.test | Personal (Enfermería) |

## Pruebas

```bash
pytest
```

Usan una base en memoria, no tocan PostgreSQL.

## Estructura

- `app/models/`: tablas.
- `app/schemas/`: datos de entrada y salida de la API.
- `app/routers/`: endpoints (por ahora, `auth`).
- `app/services/`: lógica sin base de datos (validador, horas), para probarla fácil.
- `app/deps.py`: usuario actual y permisos. En cada endpoint con `servicio_id`, llamar a `exigir_acceso_servicio`.
- `app/errors.py`: formato único de errores. Para un error propio: `raise ApiError(status, "CODIGO", "mensaje", infracciones)`.
