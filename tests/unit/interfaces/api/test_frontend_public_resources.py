from fastapi.testclient import TestClient

from interfaces.api.settings import BackendSettings
from interfaces.main import create_app


def test_public_resources_and_book_routes_are_distinct(tmp_path):
    files = {
        "index.html": "workbench",
        "assets/app.js": "app",
        "boot-theme.js": "theme",
        "fonts/typography.css": ":root { --app-font-scale: 1; }",
        "images/home/horizon.webp": "image",
        "architecture.html": "architecture",
        "favicon.png": "logo",
    }
    for name, data in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data, encoding="utf8")
    client = TestClient(create_app(BackendSettings(frontend_dir=tmp_path)))
    for name, data in files.items():
        if name != "index.html":
            response = client.get("/" + name)
            assert response.status_code == 200
            assert response.text == data
    assert client.get("/fonts/typography.css").headers["content-type"].startswith("text/css")
    assert "javascript" in client.get("/boot-theme.js").headers["content-type"]
    assert client.get("/book/a/workbench").text == "workbench"
    assert client.get("/fonts/absent.css").status_code == 404


def test_missing_static_resources_never_receive_the_spa_shell(tmp_path):
    (tmp_path / "index.html").write_text("workbench", encoding="utf8")
    client = TestClient(create_app(BackendSettings(frontend_dir=tmp_path)))
    for url in ["/boot-theme.js", "/fonts/typography.css", "/images/home/horizon.webp"]:
        assert client.get(url).status_code == 404
    assert client.get("/plugins/character-candidates").text == "workbench"
