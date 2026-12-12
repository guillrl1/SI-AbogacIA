"""Servidor HTTP que imita la API compatible con OpenAI (Groq, LM Studio...) para tests; sin red real.

``fallos`` es una lista de respuestas a devolver ANTES de responder bien, en orden: cada una es
``(codigo, cabeceras)`` o ``(codigo, cabeceras, cuerpo)``. ``rechaza_formatos`` lista los tipos de
response_format que responden 400; ``rechaza_formatos_de`` limita ese rechazo a unos modelos; ``rechaza_params``
lista parámetros (``seed``...) que responden 400 si aparecen.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable


class ServidorOpenAIFalso:
    def __init__(self, responder: Callable[[dict], str], fallos=None, rechaza_formatos=(), rechaza_formatos_de=None,
                 rechaza_params=()):
        self.responder = responder
        self.rechaza_formatos_de = set(rechaza_formatos_de) if rechaza_formatos_de else None
        self.rechaza_params = set(rechaza_params)
        self.fallos = list(fallos or [])
        self.rechaza_formatos = set(rechaza_formatos)
        self.peticiones: list[dict] = []
        servidor = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, codigo: int, cuerpo: dict, cabeceras: dict | None = None):
                datos = json.dumps(cuerpo).encode()
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(datos)))
                for k, v in (cabeceras or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(datos)

            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                payload = json.loads(self.rfile.read(n) or b"{}")
                servidor.peticiones.append(payload)
                if servidor.fallos:
                    codigo, cabeceras, *cuerpo = servidor.fallos.pop(0)
                    self._json(codigo, cuerpo[0] if cuerpo else {"error": {"message": "limite o fallo simulado"}}, cabeceras)
                    return
                for param in servidor.rechaza_params:
                    if param in payload:
                        self._json(400, {"error": {"message": f"Unknown name \"{param}\": Cannot find field."}})
                        return
                tipo = (payload.get("response_format") or {}).get("type")
                modelo_rechaza = servidor.rechaza_formatos_de is None or payload.get("model") in servidor.rechaza_formatos_de
                if tipo in servidor.rechaza_formatos and modelo_rechaza:
                    self._json(400, {"error": {"message": f"response_format {tipo} no soportado (json_schema strict)"}})
                    return
                contenido = servidor.responder(payload)
                self._json(200, {"choices": [{"message": {"role": "assistant", "content": contenido}}],
                                 "usage": {"prompt_tokens": 100, "completion_tokens": 50}})

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._hilo = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._httpd.server_address[1]}/v1"

    def __enter__(self):
        self._hilo.start()
        return self

    def __exit__(self, *a):
        self._httpd.shutdown()
        self._httpd.server_close()
