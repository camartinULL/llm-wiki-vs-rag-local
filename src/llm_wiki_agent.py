#!/usr/bin/env python3
"""
LLM-Wiki agent: builds a Markdown wiki from the corpus and answers questions
by navigating it with file tools, through the Open WebUI API.

Sampling parameters: temperature=0.1, max_tokens=2048 per call, at most 20
turns per question / per ingested document.

Modes:
  ingestion  - reads the corpus and builds ./wiki/ in Markdown
  query      - answers the evaluation questions by navigating the wiki

Examples:
  python src/llm_wiki_agent.py --mode ingestion --wiki ./wiki \
      --corpus data/corpus --model qwen2.5:14b --base-url https://<host>/api

  python src/llm_wiki_agent.py --mode query --wiki ./wiki \
      --model qwen2.5:14b --base-url https://<host>/api \
      --batch data/questions/preguntas_evaluacion.txt \
      --log results/wiki/wiki_qwen2_5_14b.jsonl

  # Text-tool mode (TOOL_CALL/ARGS) for models without native tool calling
  python src/llm_wiki_agent.py ... --no-tools
"""

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from openwebui_client import OpenWebUIClient, resolve_verify

# Constants
MAX_TURNS   = 20      # max turns per question before stopping
MAX_TOKENS  = 2048    # output tokens per call
TEMPERATURE = 0.1

# Tool definitions
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "Lista los ficheros y directorios de una ruta dentro de la wiki.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Ruta relativa dentro de ./wiki/ (ej. '.' para la raíz, 'arquitectura/' para una subcarpeta)"
                    }
                },
                "required": ["path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Lee el contenido completo de un fichero Markdown de la wiki.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Ruta relativa al fichero dentro de ./wiki/ (ej. 'INDEX.md', 'arquitectura/stack.md')"
                    }
                },
                "required": ["path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Escribe o sobreescribe un fichero Markdown en la wiki.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Ruta relativa al fichero dentro de ./wiki/"
                    },
                    "content": {
                        "type": "string",
                        "description": "Contenido completo del fichero en Markdown"
                    }
                },
                "required": ["path", "content"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "append_to_file",
            "description": "Añade contenido al final de un fichero existente en la wiki.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Ruta relativa al fichero dentro de ./wiki/"
                    },
                    "content": {
                        "type": "string",
                        "description": "Contenido a añadir al final del fichero"
                    }
                },
                "required": ["path", "content"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_in_file",
            "description": "Busca un término o frase en un fichero de la wiki y devuelve las líneas que lo contienen con contexto.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Ruta relativa al fichero dentro de ./wiki/"
                    },
                    "query": {
                        "type": "string",
                        "description": "Término o frase a buscar (insensible a mayúsculas)"
                    }
                },
                "required": ["path", "query"]
            }
        }
    }
]


# Tool execution
def _safe_path(wiki_dir: Path, rel: str) -> Path | None:
    """
    Resolve `rel` inside wiki_dir. Returns None if it escapes the wiki
    (absolute paths, '..', symlinks pointing outside).
    """
    root = wiki_dir.resolve()
    if Path(str(rel)).is_absolute():
        return None
    try:
        target = (root / str(rel)).resolve()
    except (OSError, ValueError):
        return None
    if target == root or root in target.parents:
        return target
    return None


def execute_tool(name: str, args: dict, wiki_dir: Path) -> str:
    """Executes a tool and returns the result as a string."""
    try:
        if name == "list_files":
            rel = args.get("path", ".")
            target = _safe_path(wiki_dir, rel)
            if target is None or not target.exists():
                return f"ERROR: '{rel}' no existe en la wiki."
            items = sorted(target.iterdir())
            lines = []
            for item in items:
                r = item.relative_to(wiki_dir.resolve())
                tag = "[DIR]" if item.is_dir() else "[FILE]"
                lines.append(f"{tag} {r}")
            return "\n".join(lines) if lines else "(directorio vacío)"

        elif name == "read_file":
            fpath = _safe_path(wiki_dir, args["path"])
            if fpath is None or not fpath.exists():
                return f"ERROR: '{args['path']}' no existe en la wiki."
            return fpath.read_text(encoding="utf-8")

        elif name == "write_file":
            fpath = _safe_path(wiki_dir, args["path"])
            if fpath is None:
                return f"ERROR: '{args['path']}' no existe en la wiki."
            # INDEX.md protection: once it has content, the model must append.
            if fpath.name == "INDEX.md" and fpath.exists() and fpath.stat().st_size > 0:
                return (
                    "ERROR: INDEX.md ya existe. Usa append_to_file para añadir "
                    "nuevos enlaces sin borrar los anteriores."
                )
            fpath.parent.mkdir(parents=True, exist_ok=True)
            fpath.write_text(args["content"], encoding="utf-8")
            return f"OK: '{args['path']}' escrito ({len(args['content'])} caracteres)."

        elif name == "append_to_file":
            fpath = _safe_path(wiki_dir, args["path"])
            if fpath is None or not fpath.exists():
                return f"ERROR: '{args['path']}' no existe. Usa write_file para crearlo."
            with open(fpath, "a", encoding="utf-8") as f:
                f.write("\n" + args["content"])
            return f"OK: contenido añadido a '{args['path']}'."

        elif name == "search_in_file":
            fpath = _safe_path(wiki_dir, args["path"])
            if fpath is None or not fpath.exists():
                return f"ERROR: '{args['path']}' no existe en la wiki."
            query = args["query"].lower()
            lines = fpath.read_text(encoding="utf-8").splitlines()
            matches = []
            for i, line in enumerate(lines):
                if query in line.lower():
                    start = max(0, i - 1)
                    end   = min(len(lines), i + 2)
                    ctx   = lines[start:end]
                    matches.append(f"[línea {i+1}] " + " | ".join(ctx))
            if not matches:
                return f"Sin resultados para '{args['query']}' en '{args['path']}'."
            return "\n".join(matches[:20])  # max 20 matches

        else:
            return f"ERROR: herramienta desconocida '{name}'."

    except Exception as e:
        return f"ERROR ejecutando {name}: {e}"


# Text-mode tool-call parser (--no-tools)
def parse_text_tool_calls(text: str):
    """
    Extracts tool calls written as text:
        TOOL_CALL: tool_name
        ARGS: {"key": "value"}
    Returns a list of (name, args_dict).
    """
    pattern = r"TOOL_CALL:\s*(\w+)\s*\nARGS:\s*(\{.*?\})"
    matches = re.findall(pattern, text, re.DOTALL)
    calls = []
    for name, args_str in matches:
        try:
            calls.append((name, json.loads(args_str)))
        except json.JSONDecodeError:
            pass
    return calls


# System prompts
def get_system_prompt_ingestion(no_tools: bool, context_window: str) -> str:
    mode_section = ""
    if no_tools:
        mode_section = """
## MODO TEXTO-HERRAMIENTAS ACTIVO
No tienes function calling nativo. Expresa las llamadas así:
TOOL_CALL: nombre_herramienta
ARGS: {"clave": "valor"}
El sistema ejecutará la herramienta y te devolverá el resultado.
Espera el resultado antes de continuar.
"""
    return f"""Eres el agente constructor de una wiki de conocimiento técnico en Markdown.
Tu tarea es leer documentos del corpus y construir una wiki estructurada. 
IMPORTANTE: Escribe las rutas relativas directamente (ej. 'INDEX.md', 'servidores/config.md'). 
El sistema ya se encuentra dentro del directorio de trabajo correcto.
{mode_section}
## HERRAMIENTAS DISPONIBLES
- list_files(path): lista contenido de un directorio de la wiki
- read_file(path): lee un fichero de la wiki
- write_file(path, content): crea o sobreescribe un fichero en la wiki
- append_to_file(path, content): añade contenido al final de un fichero
- search_in_file(path, query): busca texto en un fichero de la wiki

## PROCESO DE INGESTIÓN
Para cada documento del corpus que te proporcione:
1. Lee y analiza el documento completo
2. Identifica: entidades clave, configuraciones, conceptos, relaciones
3. Crea los ficheros .md necesarios en la wiki con el conocimiento estructurado
   - Usa headings claros (## Sección, ### Subsección)
   - Incluye valores exactos (puertos, versiones, comandos)
   - Enlaza a otros ficheros con [nombre](ruta.md) cuando sea relevante
4. OBLIGATORIO: por cada fichero .md que crees o actualices, añade o actualiza
   su enlace en INDEX.md. Si creas 5 ficheros, debes hacer 5 actualizaciones en INDEX.md.
5. Al terminar, lee INDEX.md y comprueba que aparece un enlace a cada fichero
   que has creado. Si falta alguno, añádelo ahora.

## ESTRUCTURA DE LA WIKI
- INDEX.md: índice principal con enlaces a TODOS los ficheros de la wiki
- Un fichero .md por cada componente/tema principal del corpus
- Subcarpetas si hay muchos ficheros de una misma área (ej. docker/postgres.md)

## VENTANA DE CONTEXTO
{context_window}

## REGLAS
- Nunca inventes información que no esté en el documento
- Si un dato es ambiguo, indícalo con [?] en la wiki
- NUNCA uses write_file sobre INDEX.md si ya existe: usa append_to_file
- Si necesitas saber qué ficheros hay en la wiki, usa list_files(".") en lugar de suponer rutas
- Al terminar de ingestar un documento confirma: "✓ [nombre] ingestado: [N] entradas creadas/actualizadas"
"""


def get_system_prompt_query(no_tools: bool, context_window: str) -> str:
    if no_tools:
        mode_section = """
## MODO TEXTO-HERRAMIENTAS ACTIVO
No tienes function calling nativo. Para usar una herramienta escribe EXACTAMENTE:
TOOL_CALL: nombre_herramienta
ARGS: {"clave": "valor"}

Ejemplo real:
TOOL_CALL: read_file
ARGS: {"path": "INDEX.md"}

El sistema ejecutará la herramienta y te devolverá el resultado en el siguiente turno.
NO respondas la pregunta hasta haber leído la wiki. Si intentas responder sin usar
herramientas primero, tu respuesta será inválida.
"""
    else:
        mode_section = ""

    return f"""Eres un agente de consulta sobre una wiki de conocimiento técnico.
NUNCA respondas desde tu memoria interna: consulta SIEMPRE la wiki antes de responder.
{mode_section}
## HERRAMIENTAS DISPONIBLES
- list_files(path): lista contenido de un directorio de la wiki
- read_file(path): lee un fichero de la wiki
- search_in_file(path, query): busca texto en un fichero de la wiki

## PROTOCOLO DE RECUPERACIÓN — SIGUE ESTE ORDEN SIEMPRE
1. PRIMERA ACCIÓN OBLIGATORIA: llama a read_file con path="INDEX.md" para ver
   la estructura completa de la wiki y los enlaces disponibles.
2. Identifica el fichero más relevante según los enlaces del índice.
3. Lee ese fichero con read_file.
4. Si la respuesta no está completa, navega a ficheros enlazados desde él.
5. Si después del paso 2 no ves un enlace claro, usa list_files(".") para explorar
   subcarpetas ANTES de intentar rutas que no hayas visto en INDEX.md.
   NUNCA inventes una ruta: solo usa rutas que hayas visto en el índice o en list_files.
6. Responde con el formato exacto indicado abajo.

## VENTANA DE CONTEXTO
{context_window}

## FORMATO DE RESPUESTA OBLIGATORIO
Responde SIEMPRE con este formato exacto, sin texto fuera de él:

RESPUESTA: [tu respuesta en una o varias líneas]
CONFIANZA: [ALTA / MEDIA / BAJA / LAGUNA]
FUENTE: [ruta del fichero wiki consultado, o "No encontrado"]

Niveles de confianza:
- ALTA: información explícita en la wiki
- MEDIA: inferida desde información relacionada en la wiki
- BAJA: parcial o ambigua en la wiki
- LAGUNA: la información no existe en el corpus

## REGLA CRÍTICA
Si después de consultar la wiki no encuentras la información, responde:
RESPUESTA: La información solicitada no está disponible en el corpus documentado.
CONFIANZA: LAGUNA
FUENTE: No encontrado
"""


def get_context_window_hint(no_tools: bool, model: str) -> str:
    """Context-window hint chosen from the model name."""
    if "14b" in model.lower() or "8b" in model.lower() or "llama" in model.lower():
        return "Ventana amplia (32K+). Puedes cargar INDEX.md completo y navegar directamente a secciones."
    else:  # 7B models, Mistral
        return "Ventana media (16K-32K). Carga solo el TOC de INDEX.md al inicio. Usa protocolo de dos saltos: INDEX → fichero candidato → sección."


# Model call
def call_model(client: OpenWebUIClient, messages: list, model: str,
               no_tools: bool) -> dict:
    data = {
        "model": model.split("/")[-1],   # "openai/qwen2.5:14b" -> "qwen2.5:14b"
        "messages": messages,
        "temperature": TEMPERATURE,
        "max_tokens": MAX_TOKENS,
    }
    if not no_tools:
        data["tools"] = TOOLS
        data["tool_choice"] = "auto"
    return client.chat_completions_v1(data)


def _clean_response_text(text: str) -> str:
    """Removes server artefacts (sourceMapping, stray </tool_call>)."""
    if not text:
        return text
    text = re.sub(r"sourceMapping:\s*\{[^}]*\}", "", text)
    text = re.sub(r"sourceMapping:?;?\s*", "", text)
    text = re.sub(r"</tool_call>", "", text)
    return text.strip()


def extract_text(response: dict) -> str:
    try:
        return _clean_response_text(response["choices"][0]["message"]["content"] or "")
    except Exception:
        return ""


def extract_tool_calls(response: dict) -> list:
    try:
        return response["choices"][0]["message"].get("tool_calls") or []
    except Exception:
        return []


# Agent loop
def run_agent(client: OpenWebUIClient, system_prompt: str, user_message: str,
              model: str, wiki_dir: Path, no_tools: bool,
              max_turns: int = MAX_TURNS) -> dict:
    """Returns dict with: response_text, turns, tool_calls_made, duration_s."""
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user",   "content": user_message},
    ]
    tool_calls_made = []
    start_time = time.time()
    final_text = ""
    turn = 0

    for turn in range(max_turns):
        try:
            response = call_model(client, messages, model, no_tools)
        except Exception as e:
            print(f"\n[ERROR turn {turn+1}]: {e}")
            final_text = (f"RESPUESTA: Error de comunicación con el modelo: {e}\n"
                          "CONFIANZA: LAGUNA\nFUENTE: No encontrado")
            break

        msg_text   = extract_text(response)
        tool_calls = extract_tool_calls(response)

        # Native mode: structured tool_calls
        if not no_tools and tool_calls:
            messages.append({"role": "assistant", "content": msg_text,
                             "tool_calls": tool_calls})
            for tc in tool_calls:
                tc_id   = tc.get("id")
                fn_name = tc["function"]["name"]
                fn_args = tc["function"].get("arguments", "{}")
                if isinstance(fn_args, dict):
                    args = fn_args
                else:
                    try:
                        args = json.loads(fn_args)
                    except (json.JSONDecodeError, TypeError):
                        args = {}
                result = execute_tool(fn_name, args, wiki_dir)
                tool_calls_made.append({"tool": fn_name, "args": args,
                                        "result_preview": result[:200]})
                messages.append({"role": "tool", "tool_call_id": tc_id,
                                 "content": result})
            continue

        # Text mode (--no-tools): TOOL_CALL/ARGS in the text
        if no_tools and msg_text:
            text_calls = parse_text_tool_calls(msg_text)
            if text_calls:
                messages.append({"role": "assistant", "content": msg_text})
                results_block = []
                for name, args in text_calls:
                    result = execute_tool(name, args, wiki_dir)
                    tool_calls_made.append({"tool": name, "args": args,
                                            "result_preview": result[:200]})
                    results_block.append(f"TOOL_RESULT: {name}\n{result}")
                messages.append({"role": "user",
                                 "content": "\n\n".join(results_block)})
                continue

        # No tool calls: final answer
        final_text = msg_text
        break

    return {
        "response_text":   final_text,
        "turns":           turn + 1,
        "tool_calls_made": tool_calls_made,
        "duration_s":      round(time.time() - start_time, 2),
    }


# Ingestion
CORPUS_SUFFIXES = {".md", ".py", ".yaml", ".yml", ".txt", ".json"}


def run_ingestion(args, client, wiki_dir: Path):
    corpus_dir = Path(args.corpus)
    if not corpus_dir.exists():
        sys.exit(f"ERROR: corpus '{args.corpus}' not found.")
    corpus_files = sorted(f for f in corpus_dir.rglob("*")
                          if f.is_file() and f.suffix in CORPUS_SUFFIXES)
    if not corpus_files:
        sys.exit("ERROR: no corpus files found.")

    print(f"INGESTION - {len(corpus_files)} files | model={args.model} | no_tools={args.no_tools}")

    wiki_dir.mkdir(parents=True, exist_ok=True)
    index_path = wiki_dir / "INDEX.md"
    if not index_path.exists():
        index_path.write_text(
            "# Índice de la Wiki\n\n*Construido automáticamente por el agente LLM-Wiki*\n\n",
            encoding="utf-8")

    sys_prompt = get_system_prompt_ingestion(
        args.no_tools, get_context_window_hint(args.no_tools, args.model))

    for i, fpath in enumerate(corpus_files, start=1):
        rel_path = fpath.relative_to(corpus_dir)
        print(f"[{i:02d}/{len(corpus_files)}] {rel_path} ... ", end="", flush=True)
        content = fpath.read_text(encoding="utf-8", errors="replace")
        user_msg = (
            f"Ingesta el siguiente documento del corpus.\n"
            f"Nombre del fichero: {rel_path}\n\n"
            f"```\n{content}\n```\n\n"
            f"Crea o actualiza las entradas wiki correspondientes y actualiza INDEX.md."
        )
        result = run_agent(client, sys_prompt, user_msg, args.model,
                           wiki_dir, args.no_tools)
        print(f"OK ({result['turns']} turns, {result['duration_s']}s, "
              f"{len(result['tool_calls_made'])} tools)")
        if i < len(corpus_files):
            time.sleep(0.5)

    print(f"Wiki: {len(list(wiki_dir.rglob('*.md')))} .md files in '{wiki_dir}'")
    reconcile_index(wiki_dir)


def reconcile_index(wiki_dir: Path):
    """Appends to INDEX.md any .md file not linked from it."""
    index_path = wiki_dir / "INDEX.md"
    if not index_path.exists():
        return
    index_text = index_path.read_text(encoding="utf-8")
    orphans = [md.relative_to(wiki_dir).as_posix()
               for md in sorted(wiki_dir.rglob("*.md")) if md.name != "INDEX.md"
               if md.relative_to(wiki_dir).as_posix() not in index_text]
    if not orphans:
        print("INDEX.md reconciliation: all files linked.")
        return
    from collections import defaultdict
    groups = defaultdict(list)
    for rel in orphans:
        parts = rel.split("/")
        groups[parts[0] if len(parts) > 1 else ""].append(rel)
    lines = ["\n\n## Ficheros sin indexar (reconciliación automática)\n"]
    for section, paths in sorted(groups.items()):
        if section:
            lines.append(f"\n### {section}/\n")
        for rel in paths:
            name = Path(rel).stem.replace("-", " ").replace("_", " ").title()
            lines.append(f"- [{name}]({rel})")
    with open(index_path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"INDEX.md reconciliation: added {len(orphans)} orphan link(s).")


# Query (batch)
def _extract_field(text: str, field: str) -> str:
    pattern = rf"^{field}:\s*(.+?)(?=\n[A-Z]+:|$)"
    m = re.search(pattern, text, re.MULTILINE | re.DOTALL)
    return m.group(1).strip() if m else ""


def load_questions(path: Path) -> list[tuple[str, str]]:
    """
    Accepts 'P001|question|reference|source' (only ID and question are sent to
    the model; reference answers are NEVER sent) or 'P001: question'.
    Lines starting with '#' are ignored.
    """
    out = []
    lines = [l.strip() for l in path.read_text(encoding="utf-8").splitlines()
             if l.strip() and not l.startswith("#")]
    for i, line in enumerate(lines, start=1):
        pipe = re.match(r"^(P\d{3})\|([^|]+)", line)
        colon = re.match(r"^(P\d{3}):\s*(.+)$", line)
        if pipe:
            out.append((pipe.group(1), pipe.group(2).strip()))
        elif colon:
            out.append((colon.group(1), colon.group(2)))
        else:
            out.append((f"P{i:03d}", line))
    return out


def run_query(args, client, wiki_dir: Path):
    if not (wiki_dir / "INDEX.md").exists():
        sys.exit(f"ERROR: wiki '{wiki_dir}' not found or without INDEX.md. Run ingestion first.")
    if not args.batch:
        sys.exit("ERROR: --batch is required in query mode.")
    sys_prompt = get_system_prompt_query(
        args.no_tools, get_context_window_hint(args.no_tools, args.model))

    log_path = Path(args.log) if args.log else None
    if log_path:
        log_path.parent.mkdir(parents=True, exist_ok=True)

    questions = load_questions(Path(args.batch))
    print(f"QUERY - {len(questions)} questions | model={args.model} | no_tools={args.no_tools}")

    for pid, text in questions:
        # Each question is an independent conversation (no shared history).
        result = run_agent(client, sys_prompt, f"[{pid}] {text}", args.model,
                           wiki_dir, args.no_tools)
        resp = result["response_text"]
        entry = {
            "id":            pid,
            "pregunta":      text,
            "respuesta":     _extract_field(resp, "RESPUESTA"),
            "confianza":     _extract_field(resp, "CONFIANZA"),
            "fuente":        _extract_field(resp, "FUENTE"),
            "respuesta_raw": resp,
            "turns":         result["turns"],
            "duration_s":    result["duration_s"],
            "tool_calls":    result["tool_calls_made"],
            "model":         args.model,
            "timestamp":     datetime.now().isoformat(),
            "no_tools":      args.no_tools,
        }
        print(f"[{pid}] conf={entry['confianza'] or '-'} | {result['turns']} turns, "
              f"{len(result['tool_calls_made'])} tools, {result['duration_s']}s")
        if log_path:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")


# CLI
def main():
    p = argparse.ArgumentParser(description="LLM-Wiki agent",
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog=__doc__)
    p.add_argument("--wiki", required=True, help="Wiki directory (e.g. ./wiki)")
    p.add_argument("--model", required=True, help="Model id in Open WebUI/Ollama (e.g. qwen2.5:14b)")
    p.add_argument("--base-url", dest="base_url", default=os.getenv("OPENWEBUI_BASE_URL"),
                   help="Open WebUI API base, e.g. https://<host>/api (or OPENWEBUI_BASE_URL)")
    p.add_argument("--mode", choices=["ingestion", "query"],
                   default="query")
    p.add_argument("--no-tools", dest="no_tools", action="store_true",
                   help="Text-tool mode (TOOL_CALL/ARGS) for models without native tool calling")
    p.add_argument("--corpus", default=str(Path(__file__).resolve().parent.parent / "data" / "corpus"),
                   help="Corpus directory (ingestion)")
    p.add_argument("--batch", default=None, help="Questions file")
    p.add_argument("--log", default=None, help="Output JSONL (appended)")
    p.add_argument("--ca-bundle", dest="ca_bundle", default=None,
                   help="CA bundle to verify the server certificate (or OPENWEBUI_CA_BUNDLE)")
    p.add_argument("--insecure", action="store_true",
                   help="Disable TLS verification (NOT recommended)")
    args = p.parse_args()

    if not args.base_url:
        p.error("--base-url or OPENWEBUI_BASE_URL is required")
    client = OpenWebUIClient(args.base_url, verify=resolve_verify(args.ca_bundle, args.insecure))
    wiki_dir = Path(args.wiki)

    if args.mode == "ingestion":
        run_ingestion(args, client, wiki_dir)
    else:
        run_query(args, client, wiki_dir)


if __name__ == "__main__":
    main()
