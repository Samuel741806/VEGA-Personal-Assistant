def test_status(client):
    response = client.get("/api/status")
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "VEGA"
    assert body["demo_mode"] is True
    assert body["search"]["provider"] == "bing"


def test_chat(client):
    response = client.post("/api/chat", json={"message": "Vanakkam!"})
    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "greeting"
    assert body["reply"]


def test_task_crud_api(client):
    created = client.post("/api/tasks", json={"title": "Review project", "due_at": "2026-12-18T10:00"})
    assert created.status_code == 201
    task_id = created.json()["task"]["id"]

    listing = client.get("/api/tasks")
    assert listing.status_code == 200
    assert any(task["id"] == task_id for task in listing.json()["tasks"])

    patched = client.patch(f"/api/tasks/{task_id}", json={"status": "done"})
    assert patched.status_code == 200
    assert patched.json()["task"]["status"] == "done"

    deleted = client.delete(f"/api/tasks/{task_id}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True


def test_memory_api(client):
    profile = client.put("/api/memory/profile", json={"name": "Meera", "goal": "Become a Data Scientist"})
    assert profile.status_code == 200
    assert profile.json()["profile"]["name"] == "Meera"

    fact = client.post("/api/memory/facts", json={"text": "I prefer evening study sessions"})
    assert fact.status_code == 201
    fact_id = fact.json()["fact"]["id"]

    summary = client.get("/api/memory")
    assert summary.status_code == 200
    body = summary.json()
    assert body["profile"]["name"] == "Meera"
    assert any(item["id"] == fact_id for item in body["facts"])

    deleted = client.delete(f"/api/memory/facts/{fact_id}")
    assert deleted.status_code == 200


def test_history_api(client):
    client.post("/api/chat", json={"message": "Hello VEGA"})
    history = client.get("/api/history")
    assert history.status_code == 200
    assert len(history.json()["messages"]) >= 2

    cleared = client.delete("/api/history")
    assert cleared.status_code == 200
    assert client.get("/api/history").json()["messages"] == []


def test_transcribe_without_key(client):
    response = client.post(
        "/api/transcribe",
        files={"file": ("sample.webm", b"fake-audio", "audio/webm")},
    )
    assert response.status_code == 503


def test_status_includes_new_capabilities(client):
    body = client.get("/api/status").json()
    assert body["version"] == "0.2.0"
    assert body["vision"]["configured"] is False
    assert body["computer_control"]["enabled"] is True
    assert body["computer_control"]["local_only"] is True
    assert any(item["id"] == "vscode" for item in body["computer_control"]["targets"])
    assert body["voice"]["whisper_ready"] is False


def test_system_control_can_be_disabled(client, monkeypatch):
    monkeypatch.setenv("VEGA_COMPUTER_CONTROL", "0")
    response = client.post("/api/system/open", json={"target": "chrome"})
    assert response.status_code == 403


def test_system_control_rejects_unknown_app(client):
    response = client.post("/api/system/open", json={"target": "definitely-not-an-app"})
    assert response.status_code == 400


def test_system_control_opens_allowlisted_app(client, monkeypatch):
    from app import system_control

    monkeypatch.setenv("VEGA_COMPUTER_CONTROL", "1")

    def fake_launch(target: str) -> dict[str, str]:
        return {"target": target, "label": "Visual Studio Code"}

    monkeypatch.setattr(system_control, "launch", fake_launch)
    response = client.post("/api/system/open", json={"target": "vs code"})
    assert response.status_code == 200
    body = response.json()
    assert body["opened"] is True
    assert body["label"] == "Visual Studio Code"


def test_chat_opens_app_through_brain(client, monkeypatch):
    from app import system_control

    monkeypatch.setenv("VEGA_COMPUTER_CONTROL", "1")
    monkeypatch.setattr(
        system_control,
        "launch",
        lambda target: {"target": target, "label": "Visual Studio Code"},
    )
    response = client.post("/api/chat", json={"message": "VEGA, VS Code open pannu"})
    body = response.json()
    assert body["intent"] == "system_open"
    assert body["actions"][0]["type"] == "app_opened"
    assert "Visual Studio Code" in body["reply"]


def test_vision_without_key(client):
    response = client.post(
        "/api/vision",
        files={"file": ("screen.png", b"fake-image", "image/png")},
        data={"question": "What's on my screen?"},
    )
    assert response.status_code == 503


def test_vision_with_key_and_mocked_model(client, monkeypatch):
    from app import vision

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")

    async def fake_analyze(data: bytes, mime: str, question: str, lang: str) -> str:
        assert data == b"fake-image"
        assert mime == "image/png"
        assert lang == "en"
        return "I can see a code editor with a Python file open."

    monkeypatch.setattr(vision, "analyze_image", fake_analyze)
    response = client.post(
        "/api/vision",
        files={"file": ("screen.png", b"fake-image", "image/png")},
        data={"question": "What's on my screen?", "lang": "en"},
    )
    assert response.status_code == 200
    assert "code editor" in response.json()["reply"]
    history = client.get("/api/history").json()["messages"]
    assert any("[screen]" in message["content"] for message in history)


def test_vision_rejects_unsupported_image_type(client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    response = client.post(
        "/api/vision",
        files={"file": ("notes.txt", b"hello", "text/plain")},
        data={"question": "Read this"},
    )
    assert response.status_code == 415
