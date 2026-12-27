from unittest.mock import Mock

import pytest
from fastapi import HTTPException

from interfaces.api.v1.core.export import export_chapter, export_novel


@pytest.mark.parametrize("export", [export_chapter, export_novel])
async def test_invalid_export_format_is_a_client_error(export):
    with pytest.raises(HTTPException) as error:
        await export("id", format="invalid", export_service=Mock())
    assert error.value.status_code == 400


async def test_missing_chapter_is_not_a_server_error(monkeypatch):
    from interfaces.api import dependencies
    from application.core.services.chapter_service import ChapterService

    monkeypatch.setattr(dependencies, "get_chapter_repository", Mock())
    monkeypatch.setattr(dependencies, "get_novel_repository", Mock())
    monkeypatch.setattr(ChapterService, "get_chapter_by_novel_and_number", Mock(return_value=None))
    with pytest.raises(HTTPException) as error:
        await export_chapter("unused", novel_id="missing", chapter_number=1, export_service=Mock())
    assert error.value.status_code == 404
