from fastapi.testclient import TestClient

from api.main import create_app
from api.settings import DEFAULT_ORIGINS, cors_origins


def test_default_origins(monkeypatch):
    monkeypatch.delenv("BASKET_CORS_ORIGINS", raising=False)
    assert cors_origins() == DEFAULT_ORIGINS


def test_cors_origins_parsing(monkeypatch):
    monkeypatch.setenv("BASKET_CORS_ORIGINS", " https://shop.example.com/ ,http://localhost:4200,, ")
    assert cors_origins() == ["https://shop.example.com", "http://localhost:4200"]
    monkeypatch.setenv("BASKET_CORS_ORIGINS", " , ")
    assert cors_origins() == DEFAULT_ORIGINS


def test_app_allows_only_configured_origins(monkeypatch):
    monkeypatch.setenv("BASKET_CORS_ORIGINS", "https://shop.example.com")
    client = TestClient(create_app())
    allowed = client.get("/api/health", headers={"Origin": "https://shop.example.com"})
    refused = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert allowed.headers["access-control-allow-origin"] == "https://shop.example.com"
    assert "access-control-allow-origin" not in refused.headers
