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

## Endpoints disponibles

Todos bajo `/api/v1`. La lista completa y probable está en `/docs`.

| Grupo | Rutas | Quién |
|---|---|---|
| Auth | `POST /auth/login`, `GET /auth/me` | todos |
| Usuarios | `GET, POST /usuarios`, `PATCH /usuarios/{id}` | admin |
| Servicios | `GET, POST /servicios`, `PATCH /servicios/{id}` | admin (cada jefe ve solo los suyos) |
| Puestos | `GET, POST /servicios/{id}/puestos` | jefe del servicio, admin |
| Personal | `GET, POST /servicios/{id}/personal`, `PATCH /personal/{id}` | jefe del servicio, admin |
| Turnos | `GET, POST /servicios/{id}/tipos-turno`, `PATCH /tipos-turno/{id}` | jefe del servicio, admin |

Detalles para tener en cuenta:

- Para agregar personal se indica la persona por `usuario_id` **o** por `email` (uno solo). El jefe no necesita conocer ids.
- Quien tiene rol `personal` necesita un puesto; el `jefe` no.
- En `PATCH /tipos-turno/{id}`, si se envía `cobertura` reemplaza la cobertura completa; si no se envía, se conserva.
- Nada se borra: se usa `activo: false`.

## Validador de reglas

`app/services/validador.py`: función pura `validar(existentes, nuevos, reglas, indisponibilidades, persona=None)`.
Devuelve una lista de `Infraccion` (regla, mensaje, asignacion_conflicto_id). Se usa una vez por persona.

| Regla | Criterio |
|---|---|
| `DESCANSO_MINIMO` | Igual al mínimo es válido; superponerse no |
| `TOPE_MENSUAL` | Cada guardia cuenta entera en el mes en que empieza |
| `MAX_CONSECUTIVAS` | Días seguidos en los que empieza una guardia, aunque cambie el mes |
| `INDISPONIBLE` | Cualquier superposición; responde 409 y no se puede forzar |

- `estado_http(infracciones)` devuelve 409 si hay una indisponibilidad y 422 si solo hay reglas.
- `puede_forzarse(infracciones)` indica si el jefe podría forzar con un motivo.
- `app/services/tiempo.py`: `intervalo_de_turno(fecha, hora_inicio, hora_fin)` calcula inicio y fin de un turno, incluso si cruza la medianoche.
- Quien llama debe pasar también las guardias de los días vecinos del mes anterior y del siguiente.
