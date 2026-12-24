"""Cliente mínimo do servidor MCP local do Affinity: corre scripts e desenha páginas.

Ativar em Configurações > Protocolo de contexto do modelo > Ativar Affinity MCP.
Só fala com este computador (::1, porta 6767).
"""
import base64
import http.client
import json
import queue
import threading

ADDRESS = ("::1", 6767)
TIMEOUT = 120


class Affinity:
    def __init__(self):
        self.events, self.count = queue.Queue(), 0
        threading.Thread(target=self._listen, daemon=True).start()
        endpoint = self._next()
        self.endpoint = "/" + endpoint.split("/", 3)[3] if endpoint.startswith("http") else endpoint
        self._call("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                  "clientInfo": {"name": "graphicsync-tests", "version": "1"}})
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        self.tool("read_sdk_documentation_topic", filename="preamble")  # exigido antes de correr scripts

    def _listen(self):
        try:
            connection = http.client.HTTPConnection(*ADDRESS, timeout=TIMEOUT)
            connection.request("GET", "/sse", headers={"Accept": "text/event-stream"})
            stream = connection.getresponse()
            data = []
            while line := stream.readline():
                line = line.decode("utf-8").rstrip("\r\n")
                if line.startswith("data:"):
                    data.append(line[5:].strip())
                elif not line and data:
                    self.events.put("\n".join(data))
                    data = []
            self.events.put(ConnectionError("o Affinity fechou a ligação"))
        except OSError as exc:
            self.events.put(exc)

    def _next(self):
        event = self.events.get(timeout=TIMEOUT)
        if isinstance(event, Exception):
            raise event
        return event

    def _post(self, message):
        connection = http.client.HTTPConnection(*ADDRESS, timeout=TIMEOUT)
        connection.request("POST", self.endpoint, json.dumps(message), {"Content-Type": "application/json"})
        connection.getresponse().read()
        connection.close()

    def _call(self, method, params):
        self.count += 1
        self._post({"jsonrpc": "2.0", "id": self.count, "method": method, "params": params})
        while True:
            try:
                reply = json.loads(self._next())
            except ValueError:
                continue
            if isinstance(reply, dict) and reply.get("id") == self.count:
                if "error" in reply:
                    raise RuntimeError(reply["error"])
                return reply["result"]

    def tool(self, name, **arguments):
        return self._call("tools/call", {"name": name, "arguments": arguments})["content"]

    def run(self, script):
        return "".join(part.get("text", "") for part in self.tool("execute_script", script=script))

    def render(self, session_uuid, spread=0):
        """JPEG da página, com o lado maior até 1024 px."""
        for part in self.tool("render_spread", document_session_uuid=session_uuid, spread_index=spread):
            if part.get("data"):
                return base64.b64decode(part["data"])
        raise RuntimeError("o Affinity não devolveu imagem")
