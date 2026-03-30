import httpx

# Reuse a single persistent client for connection pooling
_http_client = httpx.AsyncClient(timeout=120.0)


class OllamaClient:
    def __init__(self, model_name: str, base_url: str = "http://localhost:11434") -> None:
        self.model_name = model_name
        self.base_url = base_url.rstrip("/")

    async def complete(
        self,
        history: list[dict],
        tools: list[dict] | None = None,
        generation_params: dict | None = None,
    ) -> dict:
        payload = {
            "model": self.model_name,
            "messages": history,
            "stream": False,
        }
        if tools:
            payload["tools"] = tools
        if generation_params:
            options: dict = {}
            temperature = generation_params.get("temperature")
            top_p = generation_params.get("top_p")
            num_predict = generation_params.get("num_predict")
            stop_sequences = generation_params.get("stop_sequences") or []

            if temperature is not None:
                options["temperature"] = float(temperature)
            if top_p is not None:
                options["top_p"] = float(top_p)
            if num_predict is not None:
                options["num_predict"] = int(num_predict)

            if isinstance(stop_sequences, str):
                # Support quick passing as newline/comma-separated string.
                stop_list = [
                    s.strip()
                    for s in stop_sequences.replace(",", "\n").splitlines()
                    if s.strip()
                ]
            else:
                stop_list = [str(s) for s in stop_sequences if str(s).strip()] if stop_sequences else []

            if stop_list:
                options["stop"] = stop_list

            if options:
                payload["options"] = options
        response = await _http_client.post(f"{self.base_url}/api/chat", json=payload)
        response.raise_for_status()
        data = response.json()

        message = data.get("message") or {}
        return {
            "content": message.get("content", ""),
            "tool_calls": message.get("tool_calls", []),
            "usage": {
                "prompt_eval_count": data.get("prompt_eval_count"),
                "eval_count": data.get("eval_count"),
            },
        }
