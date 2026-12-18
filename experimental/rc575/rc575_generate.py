import argparse
import ast
import json
import sys
import urllib.request
from pathlib import Path

MODEL = "qwen2.5-coder:7b"
ENDPOINT = "http://127.0.0.1:11434/api/generate"
MAX_RESPONSE = 65536
SCHEMA = {
    "type": "object",
    "properties": {"source": {"type": "string"}},
    "required": ["source"],
    "additionalProperties": False,
}


def generate(task, timeout=90, *, model=MODEL):
    if not task.strip() or len(task) > 4000:
        raise ValueError("A tarefa deve conter entre 1 e 4000 caracteres.")
    payload = {
        "model": model,
        "system": (
            "Draft one standalone Python module for the supplied benign programming task. "
            "Return JSON with a single source field containing plain Python. "
            "Use the standard library. Include no markdown fences or usage examples. "
            "Before returning, check the solution against every explicit requirement, "
            "including input types, edge cases, output structure and ordering. "
            "Review whether every operation is valid for all specified inputs."
        ),
        "prompt": task,
        "format": SCHEMA,
        "stream": False,
        "options": {"temperature": 0, "num_predict": 2048, "num_ctx": 4096},
    }
    result = request_json(payload, timeout)
    if not isinstance(result, dict) or set(result) != {"source"}:
        raise ValueError("Formato de resposta inesperado.")
    source = result["source"]
    if not isinstance(source, str) or not source.strip() or len(source) > 16000:
        raise ValueError("Código vazio ou demasiado longo.")
    tree = ast.parse(source)
    if not tree.body:
        raise ValueError("O módulo gerado não tem instruções.")
    return source.rstrip() + "\n"


def request_json(payload, timeout):
    return json.loads(request_text(payload, timeout))


def request_text(payload, timeout):
    request = urllib.request.Request(
        ENDPOINT, json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), NoRedirect()
    )
    with opener.open(request, timeout=timeout) as response:
        raw = response.read(MAX_RESPONSE + 1)
    if len(raw) > MAX_RESPONSE:
        raise ValueError("Resposta do modelo excede o limite.")
    envelope = json.loads(raw)
    if not isinstance(envelope, dict) or envelope.get("done_reason") != "stop":
        raise ValueError("Resposta incompleta do modelo.")
    response = envelope.get("response")
    if not isinstance(response, str):
        raise ValueError("Resposta do modelo sem conteúdo.")
    return response


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def main():
    parser = argparse.ArgumentParser(description="Gera um rascunho Python local.")
    parser.add_argument("task")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.output.suffix != ".py":
            raise ValueError("O destino deve ter extensão .py.")
        source = generate(args.task)
        with args.output.open("x", encoding="utf-8") as file:
            file.write(source)
    except (OSError, ValueError, SyntaxError, RecursionError) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
