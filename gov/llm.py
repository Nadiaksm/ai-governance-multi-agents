"""Client Ollama minimal (HTTP, sans dépendance) avec tool calling."""
import json
import urllib.error
import urllib.request


class OllamaClient:
    def __init__(self, model="llama3.1", host="http://localhost:11434", timeout=120):
        self.model, self.host, self.timeout = model, host.rstrip("/"), timeout
        self.status = "non testé"
        self._ok = None

    @property
    def ok(self) -> bool:
        if self._ok is None:
            self._ok = self.check()
        return self._ok

    def check(self) -> bool:
        try:
            with urllib.request.urlopen(self.host + "/api/tags", timeout=3) as r:
                names = [m.get("name", "") for m in json.loads(r.read()).get("models", [])]
        except Exception as e:  # serveur éteint, mauvais hôte...
            self.status = f"Ollama injoignable sur {self.host} ({type(e).__name__})"
            return False
        if not any(n == self.model or n.split(":")[0] == self.model.split(":")[0] and (":" not in self.model or n == self.model)
                   for n in names):
            self.status = f"Modèle '{self.model}' absent. Installez-le : ollama pull {self.model}"
            return False
        self.status = f"Ollama prêt ({self.model})"
        return True

    def chat(self, messages, tools=None, fmt=None) -> dict:
        body = {"model": self.model, "messages": messages, "stream": False, "keep_alive": "30m", "options": {"temperature": 0}}
        if tools:
            body["tools"] = tools
        if fmt:
            body["format"] = fmt
        req = urllib.request.Request(self.host + "/api/chat", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.loads(r.read())["message"]
