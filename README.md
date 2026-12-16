# UrbanMove

Sistema distribuido de movilidad urbana para bicicletas y patinetes eléctricos.
Proyecto final de **Computación en la Nube** (Grado en Ingeniería Informática, ULPGC) diseñado para desplegarse de forma reproducible en **LocalStack (`dev`)** y **AWS Academy (`prod`, región `us-east-1`, rol `LabRole`)**.

## Arquitectura en una frase

Microservicios atómicos en **FastAPI** (Clean Architecture en 4 capas, tabla DynamoDB `PAY_PER_REQUEST` propia por servicio) comunicados mediante eventos de dominio (**SNS → SQS + DLQ** con idempotencia por `event_id`), funciones **AWS Lambda** (Python 3.12), Data Lake particionado en **S3** (`raw/` → `trusted/` → `curated/`), Data Marts analíticos e interfaces web ligeras.

## Requisitos

- Python 3.12+
- Docker y Docker Compose
- Terraform >= 1.6

## Servicios y puertos locales (`docker-compose.yml`)

| Componente | Puerto local | Endpoints destacados |
| --- | --- | --- |
| `localstack` (`4.14.0`) | `http://localhost:4566` | S3, DynamoDB, SNS, SQS, Lambda, Logs, IAM, STS |
| `services/availability` | `http://localhost:8001` | `/health`, `/metrics`, `/vehicles`, `/events`, `/docs` |
| `services/inventory` | `http://localhost:8002` | `/health`, `/vehicles`, `/docs` |
| `services/maintenance` | `http://localhost:8003` | `/health`, `/metrics`, `/orders`, `/docs` |
| `services/relocation` | `http://localhost:8004` | `/health`, `/metrics`, `/orders`, `/orders/plan`, `/events`, `/docs` |
| `apps/maintenance_app` | `http://localhost:8080` | UI web en `/`, `/health`, BFF `/api/*` |

## Puesta en marcha local (`dev`, LocalStack)

### Windows PowerShell

```powershell
# 1. Crear y activar entorno virtual e instalar dependencias
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# 2. Empaquetar la función Lambda (dependencias Linux x86_64 para Python 3.12)
python -m lambdas.maintenance_detector.package

# 3. Levantar LocalStack y los contenedores de servicios + App de Mantenimiento
docker compose up -d --build

# 4. Provisionar infraestructura (SNS, SQS + DLQ, S3, tablas DynamoDB y Lambda)
terraform -chdir=infra/dev init
terraform -chdir=infra/dev apply -auto-approve

# 5. (Opcional) Arrancar el relay local SQS -> POST /events para sincronizar disponibilidad y recolocación
$env:AWS_ENDPOINT_URL = "http://localhost:4566"
python -m scripts.local_event_relay
```

### Linux / macOS / WSL (Bash)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -m lambdas.maintenance_detector.package
docker compose up -d --build
terraform -chdir=infra/dev init
terraform -chdir=infra/dev apply -auto-approve
AWS_ENDPOINT_URL=http://localhost:4566 python -m scripts.local_event_relay
```

Una vez levantado, abre la **App de Mantenimiento y Operaciones** en `http://localhost:8080` y las documentaciones OpenAPI interactivas en `http://localhost:8001/docs`–`8004/docs`.

## Calidad, pruebas y validaciones

### Windows PowerShell

```powershell
ruff check .
ruff format --check .
pytest -m "not integration" --cov --cov-report=term-missing
terraform fmt -check -recursive infra
terraform -chdir=infra/dev validate
docker compose config -q
```

### Linux / macOS / WSL (Bash)

```bash
ruff check . && ruff format --check .
pytest -m "not integration" --cov --cov-report=term-missing
terraform fmt -check -recursive infra
terraform -chdir=infra/dev validate
docker compose config -q
```

## Estructura del monorepo

```text
services/     Microservicios atómicos (4 capas: domain, application, infrastructure, api + Dockerfile + tests)
lambdas/      Funciones Lambda y scripts de empaquetado determinista
apps/         Aplicaciones cliente ligeras (App de Mantenimiento y Operaciones, etc.)
scripts/      Utilidades operacionales locales (relay SQS -> HTTP POST /events)
shared/       Paquete común: eventos, AWSClientFactory, logging JSON con correlation_id, idempotencia DynamoDB
infra/
  modules/    Módulos Terraform reutilizables (messaging, storage, tablas DynamoDB, Lambdas)
  dev/        Entorno local con LocalStack 4.14.0
  prod/       Entorno AWS Academy (us-east-1, rol LabRole)
docs/         Documentación arquitectónica y decisiones técnicas
.github/      Pipelines de CI (Ruff, Pytest + cobertura, Terraform, Docker build y empaquetado Lambda)
```

## Estado de componentes

| Componente | Estado | Descripción |
| --- | --- | --- |
| `shared/` + `infra/modules/{messaging,storage}` | Completado | Contrato `DomainEvent`, `EventFactory`, `AWSClientFactory`, logging JSON, `DynamoDBProcessedEventsStore`, SNS/SQS+DLQ y S3 Data Lake |
| `services/availability` | Completado | Ciclo de vida en 9 estados obligatorios (State Pattern), `/health`, `/metrics`, `/events` idempotente, tabla DynamoDB |
| `services/inventory` | Completado | Gestión de activos bicicleta/patinete, alta atómica (`VehiclePurchased`) y baja definitiva (`VehicleRetired`) |
| `services/maintenance` | Completado | Órdenes de retirada, recarga, reparación y revisión con bloqueo atómico por vehículo, `/metrics`, eventos de ciclo de vida |
| `services/relocation` | Completado | Órdenes de recolocación entre zonas, Strategy Pattern sobre demanda, consumo idempotente de `DemandHotspotDetected`, `/metrics` |
| `lambdas/maintenance_detector` | Completado | Detección automática (batería baja, avería, exceso de usos) vía SNS → SQS + DLQ con `ReportBatchItemFailures` y empaquetado Linux x86_64 |
| `apps/maintenance_app` | Completado | Interfaz web ligera en FastAPI cubriendo las 7 operaciones de mantenimiento y operaciones con propagación de `X-Correlation-ID` |
| `identity`, `profiles`, `reservations`, `rides`, `history`, `analytics` + Lambdas analíticas + `infra/prod/` | En progreso | Resto de microservicios del ecosistema, capa analítica Parquet/DuckDB, App de Usuarios, Dashboard y despliegue AWS Academy |
