def test_root(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["name"] == "AgentKosora"


def test_healthz(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_readyz(client):
    response = client.get("/readyz")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["database"] is True
    assert "llm" in payload and payload["llm"]["enabled"] is False
    assert "ocr" in payload
    assert "rag" in payload


def test_request_id_header(client):
    response = client.get("/healthz", headers={"X-Request-ID": "abc123"})
    assert response.headers["X-Request-ID"] == "abc123"
    assert "X-Process-Time" in response.headers
