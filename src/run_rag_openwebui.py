#!/usr/bin/env python3
"""
Condition A (native Open WebUI RAG). Sends each of the 100 questions, as an
independent request without conversation history, to every custom RAG model
defined in config/models.json, and writes a ';'-separated CSV:

    MODELO;ID;RESPUESTA;FUENTE;CONFIANZA;RAW

The detailed system prompt is configured in each Open WebUI custom model
(prompts/openwebui_model_system_prompt.txt); the script sends a short format
reminder. FUENTE is taken from the first file in Open WebUI's retrieval
metadata and CONFIANZA from the first retrieval distance
(>=0.85 ALTA, >=0.75 MEDIA, >=0.60 BAJA, otherwise LAGUNA).

Usage:
  python src/run_rag_openwebui.py --base-url https://<host>/api \
      --out results/rag/resultados_RAG.csv
"""
import argparse
import json
import os
import re
from pathlib import Path

from openwebui_client import OpenWebUIClient, resolve_verify

ROOT = Path(__file__).resolve().parent.parent


# Prompts
def build_system_prompt() -> str:
    return (
        "Responde ÚNICAMENTE con una línea CSV sin cabecera ni texto adicional:\n"
        "ID;RESPUESTA;FUENTE;CONFIANZA\n"
        "FUENTE debe ser el nombre del fichero de la base de conocimiento (ej: db/README.md).\n"
        "CONFIANZA: ALTA, MEDIA, BAJA o LAGUNA."
    )


def build_user_prompt(qid: str, question: str) -> str:
    return (
        f"Pregunta ID: {qid}\n"
        f"Pregunta: {question}\n\n"
        "Responde con exactamente una línea CSV:\n"
        f"{qid};RESPUESTA;FUENTE;CONFIANZA"
    )


# Post-processing
def clean_field(field: str) -> str:
    field = field.strip()
    field = re.sub(r"[*_`\"']+", "", field)
    field = re.sub(r"\[\d+\]", "", field)
    return field.strip()


def normalize_confidence(value: str) -> str:
    value = re.sub(r"[*_`\"']+", "", value).strip().upper()
    if value in ("ALTA", "MEDIA", "BAJA", "LAGUNA"):
        return value
    if value in ("HIGH", "ALTO"):        return "ALTA"
    if value in ("MEDIUM", "MEDIO"):     return "MEDIA"
    if value in ("LOW", "BAJO"):         return "BAJA"
    if value in ("NONE", "N/A", "NULL"): return "LAGUNA"
    for key in ("ALTA", "MEDIA", "BAJA", "LAGUNA"):
        if key in value:
            return key
    return "LAGUNA"


def escape_raw(text: str) -> str:
    text = text.replace("\n", "\\n").replace('"', '""')
    return f'"RESPUESTA ORIGINAL : {text}"'


def extract_csv_line(model_text: str, expected_id: str) -> str | None:
    if not model_text:
        return None
    text = re.sub(r"```[^\n]*", "", model_text).strip()

    for line in text.splitlines():           # lines with exactly 3 ';'
        line = line.strip()
        if line.count(";") == 3:
            f = line.split(";", 3)
            return (f"{clean_field(f[0])};{clean_field(f[1]).replace(';', ',')};"
                    f"{clean_field(f[2])};{normalize_confidence(f[3])}")

    pat = re.compile(rf"{re.escape(expected_id)}\s*[;:]\s*(.+)", re.IGNORECASE)
    for line in text.splitlines():           # ID followed by content
        m = pat.search(line)
        if m:
            parts = m.group(1).strip().split(";")
            ans  = clean_field(parts[0]).replace(";", ",")
            src  = clean_field(parts[1]) if len(parts) > 1 else "No encontrado"
            conf = normalize_confidence(parts[2]) if len(parts) > 2 else "LAGUNA"
            return f"{expected_id};{ans};{src};{conf}"

    first = re.split(r"[.\n]", re.sub(r"\[\d+\]", "", text).strip())[0].strip()
    if first:                                 # free text fallback
        return f"{expected_id};{first.replace(';', ',')[:200]};No encontrado;BAJA"
    return None


def confidence_from_distance(d: float) -> str:
    if d >= 0.85:
        return "ALTA"
    if d >= 0.75:
        return "MEDIA"
    if d >= 0.60:
        return "BAJA"
    return "LAGUNA"


def load_questions(path: Path) -> dict:
    q = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            qid, text = line.split("|", 1)
            q[qid.strip()] = text.strip()
    return q


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=str(ROOT / "config" / "models.json"))
    p.add_argument("--questions", default=str(ROOT / "data" / "questions" / "preguntas_evaluacion_crudas.txt"),
                   help="File with 'ID|question' lines (no reference answers)")
    p.add_argument("--out", default=str(ROOT / "results" / "rag" / "resultados_RAG.csv"))
    p.add_argument("--base-url", dest="base_url", default=os.getenv("OPENWEBUI_BASE_URL"))
    p.add_argument("--ca-bundle", dest="ca_bundle", default=None)
    p.add_argument("--insecure", action="store_true")
    args = p.parse_args()
    if not args.base_url:
        p.error("--base-url or OPENWEBUI_BASE_URL is required")

    models = [m["rag_model"] for m in
              json.loads(Path(args.config).read_text(encoding="utf-8"))["models"]]
    questions = load_questions(Path(args.questions))
    client = OpenWebUIClient(args.base_url, verify=resolve_verify(args.ca_bundle, args.insecure))
    system_p = build_system_prompt()
    rows = []
    print(f"{len(questions)} questions x {len(models)} models")

    for model in models:
        for qid, question in questions.items():
            try:
                res = client.chat_with_sources(model, build_user_prompt(qid, question),
                                               system_prompt=system_p)
                raw = res["reply"] or ""
                line = extract_csv_line(raw, qid)
                if line:
                    f = line.split(";", 3)
                    if len(f) == 4:
                        f[2] = res["sources"][0] if res["sources"] else "No encontrado"
                        if res["distances"]:
                            f[3] = confidence_from_distance(res["distances"][0])
                    rows.append(f"{model};{';'.join(f)};{escape_raw(raw)}")
                else:
                    rows.append(f"{model};{qid};formato inválido;No encontrado;LAGUNA;{escape_raw(raw)}")
                print(f"[{model}] {qid} ok")
            except Exception as e:
                print(f"[{model}] {qid} ERROR: {e}")
                rows.append(f"{model};{qid};ERROR: {e};No encontrado;LAGUNA;")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write("MODELO;ID;RESPUESTA;FUENTE;CONFIANZA;RAW\n")
        for r in rows:
            fh.write(r + "\n")
    print(f"Saved {len(rows)} rows to {out}")


if __name__ == "__main__":
    main()
