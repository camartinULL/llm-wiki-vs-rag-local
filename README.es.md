# LLM-Wiki frente al RAG nativo de Open WebUI con modelos open-weight locales

Código y materiales para ejecutar los experimentos del artículo *"Evaluación Empírica sobre Documentación Técnica de RJusticia"* (modelos locales con Open WebUI + Ollama).

[English version: README.md](README.md)

## Descripción

Dos configuraciones responden a las mismas 100 preguntas sobre la documentación técnica de RJusticia (11 ficheros en `data/corpus/`). Toda la inferencia es local, a través de Open WebUI + Ollama.

- **Condición A, RAG nativo:** el corpus se carga como colección de conocimiento de Open WebUI, enlazada a un modelo personalizado por cada modelo base. Open WebUI se encarga del troceado, los embeddings y la recuperación. Script: `src/run_rag_openwebui.py`.
- **Condición B, LLM-Wiki:** un agente LLM construye una wiki en Markdown a partir del corpus (ingestión) y responde a cada pregunta navegando por la wiki con herramientas de ficheros (consulta). Script: `src/llm_wiki_agent.py`.

Después, un juez LLM (Claude Sonnet 4.6) puntuó las respuestas, según se describe en el artículo.

## Contenido

```
src/openwebui_client.py     Cliente REST de Open WebUI (autenticación, TLS)
src/llm_wiki_agent.py       Agente LLM-Wiki (modos ingestión y consulta)
src/run_rag_openwebui.py    Condición A: consulta a los modelos RAG de Open WebUI
config/models.json          Modelos evaluados (etiquetas de Ollama e ids de los modelos personalizados)
prompts/                    Todos los prompts usados para generar las respuestas (incluida la plantilla RAG de Open WebUI)
data/corpus/                Los 11 ficheros del corpus (documentación del repositorio rag-research-tool de RJusticia)
data/questions/             Las 100 preguntas de evaluación (con y sin respuestas de referencia)
```

## Requisitos

- Python ≥ 3.10 y `pip install -r requirements.txt`.
- Open WebUI conectado a Ollama con los modelos `qwen2.5:14b`, `qwen2.5:7b`, `llama3.1:8b` y `mistral:7b`. En el artículo se usó cuantización Q4_K_M; `ollama show <modelo>` muestra la cuantización de la etiqueta instalada.
- Una cuenta o clave API de Open WebUI con acceso a esos modelos.

Entorno en el que se ejecutó: NVIDIA DGX Spark (GB10, 128 GB de memoria unificada), Ubuntu 24.04, Ollama 0.18.3 y Open WebUI (imagen `ghcr.io/open-webui/open-webui:ollama`, junio de 2026) detrás de un proxy inverso Caddy con TLS. Debería funcionar en cualquier equipo capaz de ejecutar un modelo de 14B en Q4_K_M.

## Configuración

```bash
cp .env.example .env          # rellenar; no subirlo nunca al repositorio
set -a; source .env; set +a
```

`OPENWEBUI_BASE_URL` es la base de la API incluyendo `/api` (p. ej. `https://openwebui.example.org/api`). Para autenticarse se usa `OPENWEBUI_API_KEY`, o bien `OPENWEBUI_EMAIL` + `OPENWEBUI_PASSWORD`. Si el servidor usa una autoridad de certificación privada, indícala en `OPENWEBUI_CA_BUNDLE`.

### Preparación de Open WebUI para la Condición A

1. En Panel de administración → Configuración → Documentos, aplicar estos valores:

   | Parámetro | Valor |
   |---|---|
   | Modelo de embeddings | `sentence-transformers/all-MiniLM-L6-v2` |
   | Tamaño del lote de embeddings | 1 |
   | Tamaño de fragmento / solapamiento | 1000 / 100 |
   | Tamaño mínimo de fragmento | 0 |
   | Top K | 3 |
   | Búsqueda híbrida | Desactivada |
   | Modo de contexto completo | Desactivado |
   | Tamaño del lote de reranking | 32 |
   | Plantilla RAG | `prompts/openwebui_rag_template.txt` |

2. Crear una colección de conocimiento llamada `Documentación R-Justicia` y subir los 11 ficheros de `data/corpus/`.
3. Para cada modelo base, crear un modelo personalizado (`qwen2514b-rjusticia`, `qwen257b-rjusticia`, `llama318b-rjusticia`, `mistral7b-rjusticia`) con el system prompt de `prompts/openwebui_model_system_prompt.txt` y la colección enlazada. No se fija ningún otro parámetro del modelo.

## Ejecución

**Condición A, RAG nativo**

```bash
python src/run_rag_openwebui.py --out results/rag/resultados_RAG.csv
```

**Condición B, LLM-Wiki** (para cada modelo, primero ingestión y luego consulta). Ejemplo con Qwen 2.5 14B:

```bash
python src/llm_wiki_agent.py --mode ingestion --model qwen2.5:14b \
    --wiki wiki_qwen2_5_14b --corpus data/corpus

python src/llm_wiki_agent.py --mode query --model qwen2.5:14b \
    --wiki wiki_qwen2_5_14b \
    --batch data/questions/preguntas_evaluacion.txt \
    --log results/wiki/wiki_qwen2_5_14b.jsonl
```

Repetir con `qwen2.5:7b` y `llama3.1:8b`, y con `mistral:7b` añadiendo `--no-tools` (modo texto-herramientas, ver más abajo).

Cada pregunta se envía como una petición independiente, sin historial de conversación. El log JSONL se escribe añadiendo líneas, así que usa un fichero nuevo en cada ejecución. A los modelos solo les llegan el ID y el texto de la pregunta; nunca reciben las respuestas de referencia.

## Salidas

- RAG: `MODELO;ID;RESPUESTA;FUENTE;CONFIANZA;RAW` (una fila por modelo y pregunta).
- LLM-Wiki: una línea JSON por pregunta con la respuesta interpretada (`respuesta`, `confianza`, `fuente`), la respuesta en bruto, el número de turnos, la duración y la traza de llamadas a herramientas.

## Agente LLM-Wiki

- Herramientas sobre el directorio de la wiki: `list_files`, `read_file`, `write_file`, `append_to_file` y `search_in_file`. Las operaciones con ficheros están restringidas a ese directorio.
- Parámetros: temperatura 0,1; 2048 tokens de salida por llamada; como máximo 20 turnos.
- El modo nativo usa function calling estándar. El modo texto-herramientas (`--no-tools`) permite al modelo invocar herramientas escribiendo `TOOL_CALL: <nombre>` y `ARGS: {json}`.
- Los prompts exactos están en `prompts/` (ingestión y consulta, en modo nativo y en modo texto).

## Seguridad

Las credenciales se leen únicamente de variables de entorno. Mantén activada la verificación del certificado TLS, usa una cuenta con permisos mínimos y ejecuta el agente solo sobre corpus de confianza, porque actúa sobre ficheros siguiendo lo que indica el modelo. El corpus contiene credenciales de ejemplo por defecto del software documentado; no son credenciales de ningún despliegue real.
