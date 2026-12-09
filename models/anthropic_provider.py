import anthropic


class AnthropicProvider:
    def __init__(self, api_key: str):
        self._client = anthropic.Anthropic(api_key=api_key)

    def complete(self, *, model: str, system: list[dict], messages: list[dict], tools: list[dict] | None = None, max_tokens: int = 4096):
        kwargs = {"model": model, "max_tokens": max_tokens, "system": system, "messages": messages}
        if tools:
            kwargs["tools"] = tools
        return self._client.messages.create(**kwargs)
