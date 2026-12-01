<p align="center">
  <img src="../frontend/public/images/rjusticia.svg" alt="RJusticia Logo" height="60"/>
</p>

<h1 align="center">Manual de Usuario</h1>
<p align="center"><em>RAG Research Tool — RJusticia</em></p>

---

## Índice

1. [Introducción](#1-introducción)
2. [Requisitos previos](#2-requisitos-previos)
3. [Arquitectura del sistema](#3-arquitectura-del-sistema)
4. [Instalación y puesta en marcha](#4-instalación-y-puesta-en-marcha)
5. [Configuración de variables de entorno](#5-configuración-de-variables-de-entorno)
6. [Ollama — Gestión de modelos locales](#6-ollama--gestión-de-modelos-locales)
7. [LiteLLM — Proxy de modelos](#7-litellm--proxy-de-modelos)
8. [ETL — Ingesta de documentos](#8-etl--ingesta-de-documentos)
9. [Búsqueda — Funciones de distancia](#9-búsqueda--funciones-de-distancia)
10. [Interfaz web](#10-interfaz-web)
11. [API REST](#11-api-rest)
12. [Resolución de problemas](#12-resolución-de-problemas)

---

## 1. Introducción

**RJusticia** es una herramienta de búsqueda semántica sobre documentos legales basada en la arquitectura RAG (_Retrieval-Augmented Generation_). Permite indexar documentos PDF y realizar consultas en lenguaje natural, devolviendo los fragmentos más relevantes según similitud semántica, búsqueda de texto completo (BM25) o una combinación de ambas.

### Características principales

- Procesamiento automático de PDFs con múltiples estrategias de fragmentación
- Generación de embeddings con modelos locales (Ollama) o en la nube (OpenAI, Voyage AI)
- Búsqueda vectorial con PostgreSQL + pgvector
- Búsqueda BM25 con tokenización BERT
- Búsqueda híbrida mediante fusión de rangos ponderada (WRRF)
- Interfaz web con filtros avanzados
- API REST documentada con Swagger

---

## 2. Requisitos previos

### Software necesario

| Herramienta    | Versión mínima | Uso                            |
| -------------- | -------------- | ------------------------------ |
| Docker         | 24+            | Orquestación de servicios      |
| Docker Compose | 2.20+          | Gestión de contenedores        |
| Python         | 3.13           | ETL (ejecución local)          |
| pipenv         | Última         | Gestión de dependencias Python |
| Git            | 2.x            | Control de versiones           |

### Recursos de hardware recomendados

| Recurso        | Mínimo       | Recomendado          |
| -------------- | ------------ | -------------------- |
| RAM            | 8 GB         | 16 GB                |
| CPU            | 4 núcleos    | 8 núcleos            |
| Almacenamiento | 20 GB libres | 50 GB libres         |
| GPU            | Opcional     | NVIDIA (para Ollama) |

### GPU NVIDIA (opcional)

Para acelerar los modelos de Ollama con GPU, instalar el **NVIDIA Container Toolkit** siguiendo las instrucciones en:
`https://hub.docker.com/r/ollama/ollama#nvidia-gpu`

---

## 3. Arquitectura del sistema

### Diagrama de servicios

```
┌─────────────┐     HTTP      ┌─────────────┐
│  Frontend   │──────────────▶│   Backend   │
│  Next.js    │               │   FastAPI   │
│  :3000      │               │   :8000     │
└─────────────┘               └──────┬──────┘
                                     │
                          ┌──────────┼──────────┐
                          │                     │
                   ┌──────▼──────┐    ┌─────────▼────────┐
                   │ PostgreSQL  │    │  LiteLLM Proxy   │
                   │ + pgvector  │    │     :4000        │
                   │   :35432    │    └────────┬─────────┘
                   └─────────────┘             │
                                        ┌──────▼──────┐
                                        │   Ollama    │
                                        │   :11434    │
                                        └─────────────┘
```

### Dependencias entre servicios

```
Frontend       → depende de → Backend (saludable)
Backend        → depende de → PostgreSQL (saludable)
               → depende de → LiteLLM Proxy (saludable)
LiteLLM Proxy  → depende de → PostgreSQL (saludable)
               → depende de → Ollama (saludable)
```

### Puertos expuestos

| Servicio           | Puerto externo | Puerto interno |
| ------------------ | -------------- | -------------- |
| Frontend (Next.js) | 3000           | 3000           |
| Backend (FastAPI)  | 8000           | 8000           |
| LiteLLM Proxy      | 4000           | 4000           |
| Ollama             | 11434          | 11434          |
| PostgreSQL         | **35432**      | 5432           |

> **Nota:** PostgreSQL se expone en el puerto 35432 para evitar conflictos con instalaciones locales.

---

## 4. Instalación y puesta en marcha

### Paso 1 — Clonar el repositorio

```bash
git clone <url-del-repositorio>
cd rag-research-tool
```

### Paso 2 — Crear los archivos de entorno

Cada servicio necesita su propio archivo `.env`. Ver la sección [5. Configuración de variables de entorno](#5-configuración-de-variables-de-entorno) para los valores detallados.

```bash
# Crear los .env a partir de los ejemplos (si existen)
cp etl/.env.example etl/.env
cp litellm/.env.example litellm/.env
cp ollama/.env.example ollama/.env
cp backend/.env.example backend/.env
```

Si no existen archivos `.env.example`, crearlos manualmente siguiendo la sección 5.

### Paso 3 — Iniciar los servicios

```bash
# Iniciar todos los servicios en segundo plano
docker-compose up -d

# Monitorizar los logs en tiempo real
docker-compose logs -f

# Comprobar el estado de los servicios
docker-compose ps
```

Los servicios arrancan en el siguiente orden por dependencias: PostgreSQL → Ollama → LiteLLM → Backend → Frontend.

> **Importante:** La primera vez que se inicia Ollama, descargará los modelos configurados. Esto puede tardar varios minutos dependiendo del tamaño de los modelos y la velocidad de la conexión.

### Paso 4 — Verificar que todo funciona

```bash
# Backend saludable
curl http://localhost:8000/health

# LiteLLM proxy saludable
curl http://localhost:4000/health/readiness

# Frontend accesible
curl -o /dev/null -s -w "%{http_code}" http://localhost:3000
```

Todos deben devolver respuestas `200 OK`.

### Paso 5 — Acceder a la aplicación

| Recurso       | URL                         |
| ------------- | --------------------------- |
| Interfaz web  | http://localhost:3000       |
| API (Swagger) | http://localhost:8000/docs  |
| API (ReDoc)   | http://localhost:8000/redoc |
| LiteLLM UI    | http://localhost:4000/ui    |

### Parar los servicios

```bash
# Parar sin borrar datos
docker-compose down

# Parar y borrar volúmenes (¡borra la base de datos!)
docker-compose down -v
```

---

## 5. Configuración de variables de entorno

### 5.1 Ollama — `ollama/.env`

```env
# Lista de modelos a descargar al iniciar, separados por comas
OLLAMA_MODELS=nomic-embed-text:latest,embeddinggemma:latest
```

Los modelos se descargan automáticamente al arrancar el contenedor. Se puede omitir la versión (`:latest` por defecto).

**Modelos de embedding recomendados:**

| Modelo                     | Dimensiones | Notas                           |
| -------------------------- | ----------- | ------------------------------- |
| `nomic-embed-text:latest`  | 768         | Ligero y eficiente, recomendado |
| `embeddinggemma:latest`    | 768         | Basado en Gemma de Google       |
| `mxbai-embed-large:latest` | 1024        | Mayor precisión, más lento      |

---

### 5.2 LiteLLM — `litellm/.env`

```env
# Clave maestra del proxy (debe empezar por 'sk-')
LITELLM_MASTER_KEY=sk-mi-clave-secreta

# Base de datos que usa LiteLLM internamente
LITELLM_DATABASE_URL=postgresql://postgres:postgres@postgres:5432/litellm

# Credenciales del panel de administración
UI_USERNAME=admin
UI_PASSWORD=admin

# API keys de proveedores cloud (opcionales)
OPENAI_API_KEY=sk-...
VOYAGE_API_KEY=pa-...

# AWS Bedrock (opcional)
AWS_REGION_NAME=us-east-1
AWS_ACCESS_KEY_ID=AKIA...
AWS_SECRET_ACCESS_KEY=...
AWS_SESSION_TOKEN=...
```

---

### 5.3 ETL — `etl/.env`

```env
# Clave de la API de LiteLLM (mismo valor que LITELLM_MASTER_KEY)
LITELLM_API_KEY=sk-mi-clave-secreta

# Endpoint del proxy LiteLLM
# En desarrollo local (ETL fuera de Docker):
LITELLM_BASE_URL=http://localhost:4000
# En Docker Compose:
# LITELLM_BASE_URL=http://litellm-proxy:4000

# Conexión a la base de datos PostgreSQL
# En desarrollo local (ETL fuera de Docker):
DB_HOST=localhost
DB_PORT=35432
# En Docker Compose:
# DB_HOST=postgres
# DB_PORT=5432
DB_NAME=rag_research
DB_USER=postgres
DB_PASSWORD=postgres

# Número de fragmentos enviados en cada llamada a la API de embeddings
# Valores más altos reducen el número de llamadas HTTP pero aumentan el uso de memoria
# Recomendado: 32 para modelos locales, reducir a 8-16 para APIs con límites estrictos de RPM
EMBEDDING_BATCH_SIZE=32
```

---

### 5.4 Backend — `backend/.env`

```env
# Base de datos
DATABASE_HOST=postgres
DATABASE_PORT=5432
DATABASE_USER=postgres
DATABASE_PASSWORD=postgres
DATABASE_NAME=rag_research

# LiteLLM
LITELLM_API_URL=http://litellm-proxy:4000
LITELLM_API_KEY=sk-mi-clave-secreta

# Búsqueda híbrida WRRF
WRRF_CONSTANT=60
WRRF_TEXT_WEIGHT=0.5
WRRF_SIMILARITY_WEIGHT=0.5

# Entorno
ENVIRONMENT=production
DEBUG=false
```

> **Nota para desarrollo local:** Si el backend corre fuera de Docker, usar `DATABASE_HOST=localhost`, `DATABASE_PORT=35432` y `LITELLM_API_URL=http://localhost:4000`.

---

### 5.5 Frontend — `frontend/.env.local` y `frontend/.env.production`

```env
# URL base de la API del backend
# En desarrollo local o para uso con Docker y Docker Compose:
NEXT_PUBLIC_API_URL=http://localhost:8000
# En un despliegue remoto en producción:
# NEXT_PUBLIC_API_URL=https://api.mi-dominio.com
```

Esta variable controla a qué servidor apuntan todas las llamadas HTTP del frontend (búsqueda, funciones de distancia, información del modelo). Next.js la expone al navegador gracias al prefijo `NEXT_PUBLIC_`.

**Configuración inicial:**

```bash
cp frontend/.env.example frontend/.env.local
# Editar el archivo con la URL correcta según el entorno
```

```bash
cp frontend/.env.example frontend/.env.production
# Editar el archivo con la URL correcta según el entorno
```

> **Nota:** Los archivos `.env.local` y `.env.production` no se incluyen en el repositorio. Para uso con Docker o para un despliegue remoto en producción, crear un `.env.production` con la URL correspondiente — Next.js lo cargará automáticamente según el entorno de build.

> **IMPORTANTE:** Para uso local con Docker Compose, recuerda crear el fichero `.env.production` apuntando a `http://localhost:8000`

---

## 6. Ollama — Gestión de modelos locales

Ollama permite ejecutar modelos de lenguaje e embedding de forma local, sin enviar datos a servicios externos.

### 6.1 Añadir modelos al arranque

Editar `ollama/.env` y añadir los modelos deseados:

```env
OLLAMA_MODELS=nomic-embed-text:latest,embeddinggemma:latest,llama3.2:latest
```

Reiniciar el contenedor:

```bash
docker-compose restart ollama
```

El script de arranque descargará automáticamente los modelos que no estén ya en el volumen local.

### 6.2 Añadir modelos con el contenedor en ejecución

```bash
# Descargar un modelo específico
docker exec ollama ollama pull nomic-embed-text:latest

# Listar modelos instalados
docker exec ollama ollama list

# Eliminar un modelo
docker exec ollama ollama rm nomic-embed-text:latest
```

### 6.3 Ver estado y logs de Ollama

```bash
# Ver logs del contenedor
docker-compose logs ollama

# Ver si Ollama está listo (comprueba el archivo de flag)
docker exec ollama cat /tmp/ollama_ready
```

### 6.4 Funcionamiento del script de arranque

El script `ollama/entrypoint.sh` realiza los siguientes pasos al iniciar el contenedor:

1. Arranca el servidor Ollama en segundo plano
2. Espera 5 segundos para que el servidor esté disponible
3. Lee la variable `OLLAMA_MODELS`
4. Para cada modelo en la lista, ejecuta `ollama pull <modelo>`
5. Una vez descargados todos los modelos, crea el archivo `/tmp/ollama_ready`
6. El healthcheck de Docker verifica la existencia de ese archivo

### 6.5 Uso de GPU NVIDIA

Asegurarse de tener instalado el NVIDIA Container Toolkit. El `docker-compose.yml` ya tiene la configuración necesaria en el servicio `ollama`:

```yaml
deploy:
  resources:
    reservations:
      devices:
        - driver: nvidia
          count: all
          capabilities: [gpu]
```

---

## 7. LiteLLM — Proxy de modelos

LiteLLM actúa como puerta de entrada unificada para todos los modelos de embedding, tanto locales (Ollama) como en la nube (OpenAI, Voyage AI, AWS Bedrock).

### 7.1 Archivo de configuración

**Ubicación:** `litellm/litellm_config.yaml`

Estructura general:

```yaml
model_list:
  - model_name: <nombre-que-usará-la-app>
    litellm_params:
      model: <proveedor/nombre-modelo>
      api_base: <url-si-es-local>
      api_key: os.environ/<VARIABLE DE ENTORNO EN FICHERO .env>
    model_info:
      mode: embedding
      custom_rpm_rate_limit: <peticiones-por-minuto>
      custom_tpm_rate_limit: <tokens-por-minuto>

general_settings:
  master_key: os.environ/LITELLM_MASTER_KEY
  database_url: os.environ/LITELLM_DATABASE_URL
```

### 7.2 Modelos configurados por defecto

#### Modelos locales (Ollama)

```yaml
model_list:
  - model_name: nomic-embed-text
    litellm_params:
      model: ollama/nomic-embed-text
      api_base: http://ollama:11434
    model_info:
      mode: embedding

  - model_name: embeddinggemma
    litellm_params:
      model: ollama/embeddinggemma
      api_base: http://ollama:11434
    model_info:
      mode: embedding
```

#### Modelos en la nube (requieren API key)

> Nota: puedes comprobar los límites de peticiones y tokens en la web del proveedor, según el "Tier" que tengas asignado. Por ejemplo, para OpenAI: https://developers.openai.com/api/docs/models/text-embedding-3-small

```yaml
- model_name: openai-text-embedding-3-small
  litellm_params:
    model: text-embedding-3-small
    api_key: os.environ/OPENAI_API_KEY
  model_info:
    mode: embedding
    custom_rpm_rate_limit: 3000
    custom_tpm_rate_limit: 1000000

- model_name: openai-text-embedding-3-large
  litellm_params:
    model: openai/text-embedding-3-large
    api_key: os.environ/OPENAI_API_KEY
  model_info:
    mode: embedding
    custom_rpm_rate_limit: 3000
    custom_tpm_rate_limit: 1000000

- model_name: voyage-3-5
  litellm_params:
    model: voyage/voyage-3.5
    api_key: os.environ/VOYAGE_API_KEY
  model_info:
    mode: embedding
```

### 7.3 Añadir un nuevo modelo

#### Caso 1 — Modelo local de Ollama

1. Descargar el modelo en Ollama (ver sección 6.2)
2. Añadir la entrada en `litellm/litellm_config.yaml`:

```yaml
- model_name: mi-modelo-embedding
  litellm_params:
    model: ollama/nombre-del-modelo-en-ollama
    api_base: http://ollama:11434
  model_info:
    mode: embedding
```

3. Reiniciar LiteLLM:

```bash
docker-compose restart litellm-proxy
```

#### Caso 2 — Modelo de OpenAI

1. Añadir la API key en `litellm/.env`:

   ```env
   OPENAI_API_KEY=sk-...
   ```

2. Añadir el modelo en `litellm_config.yaml`:

```yaml
- model_name: openai-text-embedding-3-large
  litellm_params:
    model: text-embedding-3-large
    api_key: os.environ/OPENAI_API_KEY
  model_info:
    mode: embedding
```

3. Reiniciar LiteLLM:

```bash
docker-compose restart litellm-proxy
```

#### Caso 3 — Modelo personalizado con API propia

```yaml
- model_name: mi-modelo-personalizado
  litellm_params:
    model: openai/mi-modelo # Protocolo compatible con OpenAI
    api_base: http://mi-servidor:8080
    api_key: os.environ/MI_API_KEY
  model_info:
    mode: embedding
```

### 7.4 Verificar modelos disponibles

```bash
# Listar modelos registrados en LiteLLM
curl http://localhost:4000/models \
  -H "x-litellm-api-key: sk-mi-clave-secreta"

# Probar un embedding manualmente
curl -X POST http://localhost:4000/embeddings \
  -H "x-litellm-api-key: sk-mi-clave-secreta" \
  -H "Content-Type: application/json" \
  -d '{"model": "nomic-embed-text", "input": "texto de prueba"}'
```

---

## 8. ETL — Ingesta de documentos

El pipeline ETL (Extract-Transform-Load) procesa documentos PDF, genera los embeddings y los almacena en PostgreSQL para que puedan ser buscados.

### 8.1 Instalación de dependencias

```bash
cd etl
pipenv install
```

Dependencias principales:

| Paquete               | Versión | Uso                           |
| --------------------- | ------- | ----------------------------- |
| `pypdf`               | 6.1.0   | Extracción de texto de PDFs   |
| `psycopg`             | 3.2.10  | Cliente PostgreSQL            |
| `requests`            | 2.32.5  | Llamadas HTTP a LiteLLM       |
| `python-dotenv`       | 1.1.1   | Carga de variables de entorno |
| `langchain-community` | 0.3.31  | Estrategias de fragmentación  |

### 8.2 Formato del CSV

El ETL se controla mediante un archivo CSV que indica qué documentos procesar.

**Columnas requeridas:**

| Columna                | Tipo  | Valores permitidos          | Ejemplo                          |
| ---------------------- | ----- | --------------------------- | -------------------------------- |
| `document_name`        | Texto | Libre                       | `Ley Orgánica 3/2018`            |
| `document_description` | Texto | Libre                       | `Protección de datos personales` |
| `document_type`        | Enum  | `Ley`, `Sentencia` o `Auto` | `Ley`                            |
| `document_url`         | URL   | HTTP/HTTPS                  | `https://www.boe.es/...`         |
| `file_path`            | Ruta  | Relativa desde `etl/`       | `../data/RAG/ley.pdf`            |
| `effective_date`       | Fecha | `DD-MM-YYYY`                | `06-12-2018`                     |
| `end_of_validity`      | Fecha | `DD-MM-YYYY`                | `31-12-2030`                     |
| `status`               | Enum  | `Vigente` o `No Vigente`    | `Vigente`                        |

**Ejemplo de archivo CSV:**

```csv
document_name,document_description,document_type,document_url,file_path,effective_date,end_of_validity,status
Ley Orgánica 3/2018,Protección de Datos Personales,Ley,https://www.boe.es/,../../data/RAG/lopd.pdf,06-12-2018,31-12-2030,Vigente
STS 1234/2023,Sentencia sobre responsabilidad civil,Sentencia,https://www.poderjudicial.es/,../../data/RAG/sts1234.pdf,15-03-2023,15-03-2023,Vigente
```

> **Importante:** Los valores `document_type` y `status` son sensibles a mayúsculas. Usar exactamente `Ley`, `Sentencia`, `Auto`, `Vigente` o `No Vigente`.

### 8.3 Estrategias de fragmentación (chunking)

La fragmentación divide el texto de los PDFs en trozos más pequeños para mejorar la precisión de la búsqueda.

#### `page_by_page` (por defecto)

Cada página del PDF se convierte en un fragmento independiente.

- **Recomendado para:** documentos con secciones bien delimitadas por página
- **Ventaja:** preserva la estructura original del documento
- **No usa** los parámetros `--chunk-size` ni `--chunk-overlap`

#### `fixed_chunk_size`

Divide el texto en fragmentos de tamaño fijo (en caracteres), con solapamiento opcional entre fragmentos consecutivos.

- **Recomendado para:** documentos muy largos que requieren granularidad fina
- **Parámetros:** `--chunk-size` (por defecto 150) y `--chunk-overlap` (por defecto 0)
- **Separador:** saltos de línea (`\n`)

### 8.4 Ejecutar el ETL

**Paso previo:**

Entrar en la shell de pipenv:

```bash
pipenv shell
```

**Sintaxis general:**

```bash
python main.py \
  --csv-path <ruta/al/archivo.csv> \
  --model-name <nombre-del-modelo> \
  [--chunk-strategy <estrategia>] \
  [--chunk-size <tamaño>] \
  [--chunk-overlap <solapamiento>]
```

**Parámetros:**

| Parámetro          | Obligatorio | Valores                            | Por defecto    | Descripción                            |
| ------------------ | ----------- | ---------------------------------- | -------------- | -------------------------------------- |
| `--csv-path`       | Sí          | Ruta relativa desde `etl/`         | —              | Archivo CSV con la lista de documentos |
| `--model-name`     | Sí          | Ver tabla abajo                    | —              | Modelo de embedding a usar             |
| `--chunk-strategy` | No          | `page_by_page`, `fixed_chunk_size` | `page_by_page` | Estrategia de fragmentación            |
| `--chunk-size`     | No          | Entero positivo                    | `150`          | Tamaño de fragmento en caracteres      |
| `--chunk-overlap`  | No          | Entero ≥ 0                         | `0`            | Solapamiento entre fragmentos          |

**Modelos disponibles:**

| `--model-name`           | Proveedor      | Dimensiones | Requiere         |
| ------------------------ | -------------- | ----------- | ---------------- |
| `nomic-embed-text`       | Ollama (local) | 768         | Ollama corriendo |
| `embeddinggemma`         | Ollama (local) | 768         | Ollama corriendo |
| `text-embedding-3-small` | OpenAI         | 1536        | `OPENAI_API_KEY` |
| `voyage-3-5`             | Voyage AI      | variable    | `VOYAGE_API_KEY` |

**Ejemplos prácticos:**

Entramos en la shell de pipenv:

```bash
pipenv shell
```

Ejecutamos la ETL:

```bash
# Ingesta básica con modelo local, estrategia por página
python main.py \
  --csv-path ../leyes.csv \
  --model-name nomic-embed-text

# Ingesta con fragmentos fijos de 300 caracteres y 50 de solapamiento
python main.py \
  --csv-path ../leyes.csv \
  --model-name openai-text-embedding-3-small \
  --chunk-strategy fixed_chunk_size \
  --chunk-size 300 \
  --chunk-overlap 50

# Usar modelo de OpenAI
python main.py \
  --csv-path ../leyes.csv \
  --model-name openai-text-embedding-3-small \
  --chunk-strategy page_by_page
```

### 8.5 Proceso interno del ETL

El script realiza los siguientes pasos en orden:

```
1. Mostrar banner de RJusticia
2. Mostrar resumen de configuración en consola
3. Inicializar el gestor del modelo (obtener dimensiones del vector)
4. Conectar a PostgreSQL
5. Leer y validar el CSV
6. Para cada documento del CSV:
   a. Abrir el PDF desde file_path
   b. Extraer texto según la estrategia elegida
   c. Agrupar los fragmentos en lotes de EMBEDDING_BATCH_SIZE
   d. Para cada lote:
      - Llamar a LiteLLM una sola vez con todos los fragmentos del lote
      - Insertar cada fragmento con su embedding en la tabla documents
7. Actualizar el índice BM25 (tokenización BERT de todos los textos)
8. Confirmar la transacción (COMMIT)
9. En caso de error: revertir la transacción (ROLLBACK) y cerrar conexión
```

### 8.6 Esquema de la base de datos generado

El ETL crea automáticamente las tablas necesarias:

**Tabla `documents`** — almacena los fragmentos y sus embeddings:

```sql
id               SERIAL PRIMARY KEY
chunk_number     INTEGER          -- Número de fragmento dentro del documento
text             TEXT             -- Texto del fragmento
embedding        VECTOR(n)        -- Vector numérico (n = dimensiones del modelo)
embedding_bm25   bm25vector       -- Representación para búsqueda BM25
document_name    TEXT
document_description TEXT
document_type    TEXT             -- 'Ley', 'Sentencia' o 'Auto'
document_file_name TEXT
document_url     TEXT
effective_date   DATE
end_of_validity  DATE
document_status  TEXT             -- 'Vigente' o 'No Vigente'
```

**Tabla `application_control`** — metadatos de la ingesta:

```sql
model_name       TEXT
model_dimensions INTEGER
chunk_size       INTEGER
chunk_overlap    INTEGER
chunk_strategy   TEXT
table_name       TEXT
created_at       TIMESTAMP WITH TIME ZONE
```

---

## 9. Búsqueda — Funciones de distancia

### 9.1 Tipos de búsqueda

#### TEXT — Búsqueda por texto (BM25)

Búsqueda clásica de palabras clave usando el algoritmo BM25. No requiere embeddings. Útil para buscar términos jurídicos exactos.

- Parámetro de filtrado: `score` (puntuación mínima de relevancia)
- Resultados ordenados por relevancia descendente

#### SIMILARITY — Búsqueda semántica vectorial

Compara la consulta del usuario (convertida a embedding) con los embeddings de los fragmentos almacenados.

- Parámetro de filtrado: `threshold` (distancia máxima)
- Resultados ordenados por distancia (menor = más similar)
- Requiere especificar una función de distancia

#### BOTH — Búsqueda híbrida (WRRF)

Combina los resultados de TEXT y SIMILARITY mediante **Weighted Reciprocal Rank Fusion**, equilibrando la búsqueda por palabras clave y la semántica.

- Pesos iguales por defecto (50% texto, 50% similitud), configurables mediante `WRRF_TEXT_WEIGHT` y `WRRF_SIMILARITY_WEIGHT`
- Constante de suavizado configurable mediante `WRRF_CONSTANT` (por defecto 60)
- Desduplicación automática de resultados
- Los resultados incluyen la puntuación `wrrf_score`

### 9.2 Funciones de distancia disponibles

| Función               | Operador SQL | Rango   | Mejor valor | Uso recomendado                                 |
| --------------------- | ------------ | ------- | ----------- | ----------------------------------------------- |
| **Coseno**            | `<=>`        | [0, 2]  | 0           | Documentos de texto, búsqueda semántica general |
| **Euclídea (L2)**     | `<->`        | [0, ∞)  | 0           | Propósito general                               |
| **Producto interior** | `<#>`        | (−∞, ∞) | Mínimo      | Cuando la magnitud del vector importa           |
| **Manhattan (L1)**    | `<+>`        | [0, ∞)  | 0           | Métrica robusta ante valores atípicos           |

**Recomendación para documentos legales:** usar **Coseno** como función por defecto, ya que es invariante a la magnitud del vector y funciona bien con embeddings de texto.

### 9.3 Guía de selección de función de distancia

```
¿Estás buscando documentos de texto?
  └─ Sí → Coseno (recomendado) o L2 (general)

¿Necesitas que la magnitud del vector influya?
  └─ Sí → Producto interior negativo

¿Necesitas robustez ante outliers?
  └─ Sí → Manhattan (L1)
```

> **Nota sobre normalización de vectores**
>
> En la versión actual del sistema se asume que todos los vectores de embedding almacenados en la base de datos están **normalizados en norma L2** (‖v‖₂ = 1). Bajo esta condición, la distancia coseno y la distancia euclídea (L2) son equivalentes salvo un factor constante, por lo que sus resultados de ordenación son intercambiables. Si en el futuro se incorporaran embeddings sin normalizar, será necesario revisar esta asunción y, en su caso, aplicar una etapa de normalización durante la ingesta o ajustar la función de distancia empleada.
> Esta condición se cumple para los modelos proporcionados por Ollama, OpenAI y VoyageAI:
>
> - Ollama: https://docs.ollama.com/capabilities/embeddings#generate-embeddings
> - OpenAI: https://platform.openai.com/docs/guides/embeddings#which-distance-function-should-i-use
> - VoyageAI: https://docs.voyageai.com/docs/faq#which-similarity-function-should-i-use

---

## 10. Interfaz web

La interfaz web está disponible en **http://localhost:3000** una vez iniciados los servicios.

### 10.1 Componentes de la interfaz

**Barra de búsqueda**

- Campo de texto con soporte para múltiples líneas
- Envío con `Enter` (nueva línea con `Shift+Enter`)

**Filtros de búsqueda**

- **Tipo de búsqueda:** Texto, Similitud o Híbrida
- **Función de distancia:** Selector con descripción de cada opción (activo solo en Similitud y Ambos)
- **Umbral de distancia:** Entrada numérica para la distancia máxima (threshold)
- **Umbral de puntuación:** Entrada numérica para la relevancia mínima de la puntuación de BM25 (score)
- **Tipo de documento:** Filtrar por Ley, Sentencia o Todos

**Resultados**

- Cada resultado muestra: nombre del documento, tipo, descripción, fragmento de texto, fecha de vigencia y puntuación de relevancia
- Enlace directo al documento original (URL)

### 10.2 Flujo de uso típico

1. Introducir la consulta en lenguaje natural (p. ej., _"responsabilidad civil por daños medioambientales"_)
2. Seleccionar el tipo de búsqueda (**Ambos** para mejores resultados)
3. Elegir **Coseno** como función de distancia
4. Ajustar el umbral si se desea controlar la precisión
5. Filtrar por tipo de documento si procede
6. Revisar los resultados y acceder al documento original desde el enlace

---

## 11. API REST

La API está documentada con Swagger en **http://localhost:8000/docs**.

### 11.1 Endpoints disponibles

#### `GET /health`

Comprueba que el backend está funcionando.

```bash
curl http://localhost:8000/health
# {"status": "healthy"}
```

---

#### `GET /api/v1/search/data_information`

Devuelve la configuración usada en la última ingesta ETL.

```bash
curl http://localhost:8000/api/v1/search/data_information
```

```json
{
  "model_name": "nomic-embed-text",
  "model_dimensions": 768,
  "chunk_size": 150,
  "chunk_overlap": 0,
  "chunk_strategy": "page_by_page",
  "created_at": "2026-01-15T10:30:00Z"
}
```

---

#### `GET /api/v1/search/distance-functions`

Lista todas las funciones de distancia disponibles con sus metadatos.

```bash
curl http://localhost:8000/api/v1/search/distance-functions
```

---

#### `POST /api/v1/search/search`

Realiza una búsqueda sobre los documentos indexados.

**Cuerpo de la petición:**

```json
{
  "query": "responsabilidad civil extracontractual",
  "search_type": "BOTH",
  "distance_function": "COSINE",
  "threshold": 0.5,
  "score": 10.0,
  "document_type": "ALL"
}
```

**Campos:**

| Campo               | Tipo   | Obligatorio | Valores                                  | Descripción                                         |
| ------------------- | ------ | ----------- | ---------------------------------------- | --------------------------------------------------- |
| `query`             | String | Sí          | —                                        | Texto de la consulta                                |
| `search_type`       | Enum   | No          | `TEXT`, `SIMILARITY`, `BOTH`             | Tipo de búsqueda (por defecto `BOTH`)               |
| `distance_function` | Enum   | Condicional | `COSINE`, `L2`, `INNER_PRODUCT`, `L1`    | Requerido para `SIMILARITY` y `BOTH`                |
| `threshold`         | Float  | No          | Depende de la función de distancia       | Distancia máxima (solo para `SIMILARITY`/`BOTH`)    |
| `score`             | Float  | No          | <= 0 (cuanto más bajo, mejor puntuación) | Umbral de puntuación BM25 (solo para `TEXT`/`BOTH`) |
| `document_type`     | Enum   | No          | `LEY`, `SENTENCIA`, `ALL`                | Filtro por tipo de documento                        |

**Ejemplo de respuesta:**

```json
[
  {
    "id": 42,
    "chunk_number": 3,
    "text": "El artículo 1902 del Código Civil establece que el que por acción u omisión...",
    "document_name": "Código Civil Español",
    "document_description": "Código Civil aprobado por Real Decreto de 24 de julio de 1889",
    "document_file_name": "codigo_civil.pdf",
    "document_type": "Ley",
    "document_url": "https://www.boe.es/buscar/act.php?id=BOE-A-1889-4763",
    "effective_date": "1889-07-24T00:00:00",
    "end_of_validity": "9999-12-31T00:00:00",
    "document_status": "Vigente",
    "distance_function": "COSINE",
    "distance": 0.123,
    "bm25_score": -4.56,
    "wrrf_score": 0.87
  }
]
```

**Ejemplo con curl:**

```bash
curl -X POST http://localhost:8000/api/v1/search/search \
  -H "Content-Type: application/json" \
  -d '{
    "query": "exoneración de responsabilidad penal por inteligencia artificial",
    "search_type": "BOTH",
    "distance_function": "COSINE",
    "document_type": "SENTENCIA"
  }'
```

---

## 12. Resolución de problemas

### El contenedor de Ollama no pasa el healthcheck

**Síntoma:** `docker-compose ps` muestra Ollama como `unhealthy` después de varios minutos.

**Causa probable:** Los modelos tardan mucho en descargarse.

**Solución:**

```bash
# Ver qué está haciendo Ollama
docker-compose logs ollama

# Aumentar el tiempo de espera en docker-compose.yml
healthcheck:
  retries: 200  # Aumentar este valor
```

---

### Error al ejecutar el ETL: `Connection refused` a LiteLLM

**Síntoma:** `requests.exceptions.ConnectionError: ... Connection refused`

**Causa probable:** El ETL se ejecuta fuera de Docker y usa la URL interna de Docker.

**Solución:** Cambiar en `etl/.env`:

```env
LITELLM_ENDPOINT=http://localhost:4000
```

---

### El ETL falla con `Invalid document_type`

**Síntoma:** Error de validación al leer el CSV.

**Causa probable:** El campo `document_type` tiene un valor distinto de `Ley`, `Sentencia` o `Auto`.

**Solución:** Revisar el CSV y asegurarse de usar exactamente `Ley`, `Sentencia` o `Auto` (con mayúscula inicial, sin espacios extra).

---

### La búsqueda no devuelve resultados

**Posibles causas y soluciones:**

1. **No hay documentos indexados:** Ejecutar el ETL primero.
2. **Umbral demasiado bajo:** Aumentar el valor de los umbrales de distancia y puntuación o eliminarlos.
3. **Tipo de búsqueda incorrecto:** Probar con `TEXT` solo para verificar que hay datos.

```bash
# Verificar que hay datos en la base de datos
psql -h localhost -p 35432 -U postgres -d rag_research \
  -c "SELECT COUNT(*) FROM documents;"
```

---

### Los servicios no arrancan en el orden correcto

**Síntoma:** Backend o LiteLLM fallan al arrancar.

**Solución:**

```bash
# Parar todo y reiniciar
docker-compose down
docker-compose up -d

# O reiniciar un servicio específico
docker-compose restart backend
```

---

### Borrar y reiniciar la base de datos

> **Advertencia:** Esta operación elimina todos los documentos indexados de forma irreversible.

```bash
docker-compose down -v
docker-compose up -d
```

---

## Apéndice — Referencia rápida

### Comandos Docker más usados

```bash
# Iniciar todos los servicios
docker-compose up -d

# Ver estado de los servicios
docker-compose ps

# Ver logs de un servicio
docker-compose logs -f <servicio>
# Servicios: frontend, backend, litellm-proxy, ollama, postgres

# Reiniciar un servicio
docker-compose restart <servicio>

# Parar sin borrar datos
docker-compose down

# Parar y borrar todo (¡incluida la base de datos!)
docker-compose down -v
```

### Comandos ETL más usados

```bash
cd etl

# Acceder a la shell de pipenv (desde el directorio "etl")
pipenv shell

# Ingesta básica (recomendada para empezar)
python main.py --csv-path ../leyes.csv --model-name nomic-embed-text

# Ingesta con fragmentos fijos
python main.py \
  --csv-path ../leyes.csv \
  --model-name nomic-embed-text \
  --chunk-strategy fixed_chunk_size \
  --chunk-size 300 \
  --chunk-overlap 50
```

### URLs de acceso rápido

| Servicio     | URL                        |
| ------------ | -------------------------- |
| Interfaz web | http://localhost:3000      |
| API Swagger  | http://localhost:8000/docs |
| LiteLLM UI   | http://localhost:4000/ui   |
| Ollama API   | http://localhost:11434     |

---

_Versión del documento: 1.0 — Marzo 2026_
