"""API validation must happen before looking up or mutating the manuscript."""
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from application.core.services.novel_service import NovelService
from domain.novel.entities.novel import Novel, NovelStage
from domain.novel.value_objects.novel_id import NovelId
from interfaces.api.middleware.error_handler import add_error_handlers
from interfaces.api.v1.core.novels import get_novel_service, router


@pytest.fixture
def stage_api():
    novels = Mock()
    novels.get_by_id.return_value = Novel(
        id=NovelId("book"), title="测试", author="作者", target_chapters=10,
        stage=NovelStage.PLANNING,
    )
    service = NovelService(novels, Mock())
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_novel_service] = lambda: service
    add_error_handlers(app)
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client, novels


def test_unknown_stage_returns_field_error_before_accessing_repository(stage_api):
    client, novels = stage_api
    result = client.put("/novels/book/stage", json={"stage": "typo"})

    assert result.status_code == 422
    assert result.json()["details"][0]["field"] == "body.stage"
    novels.get_by_id.assert_not_called()
    novels.save.assert_not_called()


def test_valid_stage_persists_and_missing_novel_still_returns_404(stage_api):
    client, novels = stage_api
    result = client.put("/novels/book/stage", json={"stage": "writing"})

    assert result.status_code == 200
    assert result.json()["stage"] == "writing"
    assert novels.save.call_args.args[0].stage is NovelStage.WRITING

    novels.get_by_id.return_value = None
    assert client.put("/novels/missing/stage", json={"stage": "writing"}).status_code == 404
    novels.save.assert_called_once()
