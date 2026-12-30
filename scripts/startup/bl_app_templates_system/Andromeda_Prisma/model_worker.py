# SPDX-License-Identifier: GPL-3.0-or-later
"""One opt-in request to the local model server. Isolated from Blender and MCP."""

import http.client
import json
import sys

LIMIT = 128 * 1024


def ask(data):
    connection = http.client.HTTPConnection("127.0.0.1", 11434, timeout=150)
    try:
        connection.request(
            "POST",
            "/v1/chat/completions",
            body=json.dumps(data).encode(),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        response = connection.getresponse()
        if response.status != 200:
            return {"error": f"HTTP {response.status} · Revisa el nombre del modelo y el servidor local."}
        raw = response.read(LIMIT + 1)
        if len(raw) > LIMIT:
            return {"error": "El modelo envió una respuesta demasiado grande."}
        body = json.loads(raw)
        content = body["choices"][0]["message"]["content"]
        if not isinstance(content, str) or len(content) > 64000:
            return {"error": "Se esperaba una respuesta de texto."}
        return {"content": content}
    except (OSError, http.client.HTTPException):
        return {"error": "No responde el servidor local (127.0.0.1, puerto 11434)."}
    except (IndexError, KeyError, TypeError, ValueError, RecursionError):
        return {"error": "El servidor local devolvió una respuesta no válida."}
    finally:
        connection.close()


if __name__ == "__main__":
    print(json.dumps(ask(json.load(sys.stdin))), flush=True)
