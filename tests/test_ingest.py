import json
from datetime import date, timedelta

import httpx
import pytest
import respx
from tenacity import wait_none

from ofmonitor.config import today
from ofmonitor.ingest import IngestError, download, ingest, read_bronze

DAY = date(2026, 12, 1)


@respx.mock
def test_retries_transient_errors(settings):
    route = respx.get(settings.directory_url).mock(
        side_effect=[
            httpx.Response(503),
            httpx.ReadTimeout("lento"),
            httpx.Response(200, text="[]"),
        ]
    )
    assert download(settings, wait=wait_none()) == b"[]"
    assert route.call_count == 3


@respx.mock
def test_does_not_retry_permanent_errors(settings):
    route = respx.get(settings.directory_url).mock(return_value=httpx.Response(404))
    with pytest.raises(httpx.HTTPStatusError):
        download(settings, wait=wait_none())
    assert route.call_count == 1


@respx.mock
def test_gives_up_after_configured_attempts(settings):
    route = respx.get(settings.directory_url).mock(return_value=httpx.Response(500))
    with pytest.raises(httpx.HTTPStatusError):
        download(settings, wait=wait_none())
    assert route.call_count == settings.http_attempts


@respx.mock
def test_same_day_is_downloaded_once(lake, settings):
    body = json.dumps([{"OrganisationId": "1"}])
    route = respx.get(settings.directory_url).mock(return_value=httpx.Response(200, text=body))
    first = ingest(lake, settings, today())
    assert ingest(lake, settings, today()) == first
    assert route.call_count == 1
    assert read_bronze(lake, today()) == [{"OrganisationId": "1"}]


def test_refuses_to_label_todays_data_as_the_past(lake, settings):
    with pytest.raises(IngestError, match="só fornece o estado de hoje"):
        ingest(lake, settings, today() - timedelta(days=1))


@pytest.mark.parametrize("content", ["<html>erro</html>", "[]", '{"a": 1}'])
def test_rejects_unusable_payload(lake, settings, tmp_path, content):
    file = tmp_path / "x.json"
    file.write_text(content)
    with pytest.raises(IngestError):
        ingest(lake, settings, DAY, file=file)
    assert lake.list("bronze") == []
