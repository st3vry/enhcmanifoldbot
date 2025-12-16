import sys
import types

from manifoldbot.ai import openai_client


def _make_stub_response(content: str):
    class Choice:
        def __init__(self, content):
            self.message = types.SimpleNamespace(content=content)

    class Response:
        def __init__(self, content):
            self.choices = [Choice(content)]

    return Response(content)


def test_json_parsing(monkeypatch):
    # Stub openai.OpenAI to return a JSON response
    stub_openai = types.SimpleNamespace()

    def _create(**kwargs):
        return _make_stub_response('{"llm_probability": 0.6, "confidence": 0.7, "reasoning": "test"}')

    class Client:
        def __init__(self, api_key=None):
            pass

        class chat:
            class completions:
                @staticmethod
                def create(**kwargs):
                    return _make_stub_response('{"llm_probability": 0.6, "confidence": 0.7, "reasoning": "test"}')

    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=lambda api_key=None: Client()))

    res = openai_client.analyze_market_with_gpt("Q", "D", 0.5, model="gpt-4", api_key="x")
    assert res["success"] is True
    assert abs(res["llm_probability"] - 0.6) < 1e-6
    assert abs(res["confidence"] - 0.7) < 1e-6


def test_fallback_parsing(monkeypatch):
    # Stub openai to return a free-text response
    class Client:
        def __init__(self, api_key=None):
            pass

        class chat:
            class completions:
                @staticmethod
                def create(**kwargs):
                    return _make_stub_response("PROBABILITY: 60%\nCONFIDENCE: 70%\nREASONING: Because")

    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=lambda api_key=None: Client()))

    res = openai_client.analyze_market_with_gpt("Q", "D", 0.5, model="gpt-4", api_key="x")
    assert res["success"] is True
    assert abs(res["llm_probability"] - 0.6) < 1e-6
    assert abs(res["confidence"] - 0.7) < 1e-6
