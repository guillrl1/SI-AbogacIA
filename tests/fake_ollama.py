"""Servidor HTTP que imita la API de Ollama (para tests; no usa ningún modelo).

``responder(payload) -> str`` recibe el JSON de /api/chat y devuelve el contenido del mensaje.
/api/embed devuelve vectores del HashEmbedder; /api/tags lista los modelos indicados.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable

from abogacia.rag.embeddings import HashEmbedder


class ServidorOllamaFalso:
    def __init__(self, responder: Callable[[dict], str], modelos: list[str] | None = None):
        self.responder = responder
        self.modelos = modelos if modelos is not None else ["llama3.2:3b", "qwen2.5:7b", "llama3.1:8b", "bge-m3:latest"]
        self.peticiones: list[tuple[str, dict]] = []
        # Opcional: ``embed_hook(payload) -> (codigo_http, cuerpo_json)`` para simular fallos de /api/embed.
        self.embed_hook: Callable[[dict], tuple[int, dict]] | None = None
        self.dimension_embed = 128
        servidor = self
        embs: dict[int, HashEmbedder] = {}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):  # silencio
                pass

            def _json(self, codigo: int, cuerpo: dict):
                datos = json.dumps(cuerpo).encode()
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(datos)))
                self.end_headers()
                self.wfile.write(datos)

            def do_GET(self):
                if self.path == "/api/tags":
                    self._json(200, {"models": [{"name": m} for m in servidor.modelos]})
                else:
                    self._json(404, {"error": "no encontrado"})

            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                payload = json.loads(self.rfile.read(n) or b"{}")
                servidor.peticiones.append((self.path, payload))
                if self.path == "/api/chat":
                    if payload.get("model") not in servidor.modelos:
                        self._json(404, {"error": f"model '{payload.get('model')}' not found"})
                        return
                    contenido = servidor.responder(payload)
                    self._json(200, {"message": {"role": "assistant", "content": contenido},
                                     "prompt_eval_count": 120, "eval_count": 60, "done": True})
                elif self.path == "/api/pull" and payload.get("model") == "modelo-roto:1b":
                    cuerpo = (json.dumps({"error": "pull model manifest: file does not exist"}) + "\n").encode()
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(cuerpo)))
                    self.end_headers()
                    self.wfile.write(cuerpo)
                elif self.path == "/api/pull":
                    cuerpo = (json.dumps({"status": "pulling manifest"}) + "\n"
                              + json.dumps({"status": "downloading", "total": 100, "completed": 50}) + "\n"
                              + json.dumps({"status": "success"}) + "\n").encode()
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(cuerpo)))
                    self.end_headers()
                    self.wfile.write(cuerpo)
                elif self.path == "/api/embed":
                    entradas = payload["input"]
                    entradas = [entradas] if isinstance(entradas, str) else entradas
                    if servidor.embed_hook is not None:
                        codigo, cuerpo = servidor.embed_hook(payload)
                        self._json(codigo, cuerpo)
                        return
                    emb = embs.setdefault(servidor.dimension_embed, HashEmbedder(servidor.dimension_embed))
                    self._json(200, {"embeddings": emb.documentos(entradas)})
                else:
                    self._json(404, {"error": "no encontrado"})

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._hilo = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._httpd.server_address[1]}"

    def __enter__(self):
        self._hilo.start()
        return self

    def __exit__(self, *a):
        self._httpd.shutdown()
        self._httpd.server_close()
