import gzip
import io
import json
import zipfile
from urllib.error import HTTPError

import pytest
from app.config import Settings
from app.officer_messages import (
    OCR_BUSY,
    OCR_KEY_MISSING,
    OCR_KEY_REJECTED,
    OCR_TIMEOUT,
    OCR_TOO_MANY_PAGES,
    OCR_UNSUPPORTED,
    SCAN_UNREADABLE,
)
from app.providers.sarvam import SarvamCallError, SarvamOcr
from pypdf import PdfReader, PdfWriter

DATABASE = "postgresql+psycopg://ufir:ufir@localhost:5432/ufir_test"
SECRET = "test-key-value"


def _settings(**overrides) -> Settings:
    values = {
        "app_env": "dev",
        "database_url": DATABASE,
        "jwt_secret": "test-secret-not-the-dev-default-32b",
        "ocr_provider": "sarvam",
        "llm_provider": "mock",
        "embedding_provider": "sarvam",
        "speech_provider": "sarvam",
        "sarvam_api_key": SECRET,
        "sarvam_ocr_model": "",
        "sarvam_ocr_language": "",
    }
    values.update(overrides)
    return Settings(**values)


def _ocr(**overrides) -> SarvamOcr:
    client = SarvamOcr(_settings(**overrides))
    client._sleep = lambda _seconds: None
    return client


def _pdf(pages: int) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=200)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


class _Response:
    def __init__(self, status: int, payload) -> None:
        self.status = status
        self._body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _pdf_in(body: bytes) -> bytes:
    start = body.find(b"%PDF")
    end = body.rfind(b"%%EOF")
    return body[start : end + 5]


def test_eleven_page_pdf_is_split_and_merged_in_order(monkeypatch, tmp_path):
    path = tmp_path / "long.pdf"
    path.write_bytes(_pdf(11))
    jobs: dict[str, int] = {}
    posts: list[int] = []

    def fake(request, timeout=60):
        url = request.full_url
        if request.get_method() == "POST":
            count = len(PdfReader(io.BytesIO(_pdf_in(request.data))).pages)
            job_id = f"job-{len(posts) + 1}"
            posts.append(count)
            jobs[job_id] = count
            assert b'name="output_format"' in request.data
            assert b'name="model"' not in request.data
            assert b'name="language"' not in request.data
            return _Response(201, {"job_id": job_id, "status": "pending", "run_id": "run"})
        job_id = url.split("/job/")[1].split("/")[0]
        count = jobs[job_id]
        usage = {
            "pages_total": count,
            "pages_processed": count,
            "pages_succeeded": count,
            "pages_failed": 0,
        }
        if url.endswith("/status"):
            return _Response(200, {"status": "completed", "usage": usage})
        if "/results" in url:
            pages = [
                {"page_number": number, "content": f"<p>Line {number} of {job_id}</p>"}
                for number in range(1, count + 1)
            ]
            return _Response(
                200,
                {"type": "digitise", "documents": [{"pages": pages}], "usage": usage},
            )
        return _Response(404, {"detail": "no download"})

    monkeypatch.setattr("app.providers.docai.urlopen", fake)
    result = _ocr().extract_text(file_path=str(path), language=None)
    assert posts == [10, 1]
    assert [page["page"] for page in result.raw["pages"]] == list(range(1, 12))
    assert result.raw["pages"][0]["text"] == "Line 1 of job-1"
    assert result.raw["pages"][9]["text"] == "Line 10 of job-1"
    assert result.raw["pages"][10]["text"] == "Line 1 of job-2"
    assert result.text.index("Line 1 of job-1") < result.text.index("Line 1 of job-2")
    assert [span["page"] for span in result.spans] == list(range(1, 12))
    assert all(span["box"] is None for span in result.spans)
    assert result.raw["positions"] == "page_only"
    assert result.raw["page_count"] == 11
    assert result.raw["model"] == "default"


def test_empty_key_does_not_call_the_network(monkeypatch):
    def forbid(request, timeout=60):
        raise AssertionError("network")

    monkeypatch.setattr("app.providers.docai.urlopen", forbid)
    ocr = _ocr(sarvam_api_key="")
    with pytest.raises(SarvamCallError) as caught:
        ocr.extract_text(file_path="page.pdf", language=None)
    assert caught.value.officer_message == OCR_KEY_MISSING


def test_rejected_key_is_redacted_and_retried_as_bearer(monkeypatch, tmp_path):
    path = tmp_path / "page.pdf"
    path.write_bytes(_pdf(1))
    calls = []

    def fake(request, timeout=60):
        calls.append(request)
        body = json.dumps({"detail": SECRET}).encode()
        raise HTTPError(request.full_url, 403, "no", None, io.BytesIO(body))

    monkeypatch.setattr("app.providers.docai.urlopen", fake)
    with pytest.raises(SarvamCallError) as caught:
        _ocr().extract_text(file_path=str(path), language=None)
    assert caught.value.officer_message == OCR_KEY_REJECTED
    assert SECRET not in caught.value.technical
    assert len(calls) == 2
    first = {key.lower(): value for key, value in calls[0].header_items()}
    second = {key.lower(): value for key, value in calls[1].header_items()}
    assert first["api-subscription-key"] == SECRET
    assert "authorization" not in first
    assert second["authorization"] == f"Bearer {SECRET}"
    assert "api-subscription-key" not in second


def test_rate_limit_retries_then_says_busy(monkeypatch, tmp_path):
    path = tmp_path / "page.pdf"
    path.write_bytes(_pdf(1))
    calls = {"n": 0}

    def fake(request, timeout=60):
        calls["n"] += 1
        return _Response(429, {"detail": "rate"})

    monkeypatch.setattr("app.providers.docai.urlopen", fake)
    with pytest.raises(SarvamCallError) as caught:
        _ocr().extract_text(file_path=str(path), language=None)
    assert calls["n"] == 3
    assert caught.value.officer_message == OCR_BUSY


def test_page_limit_error_is_not_retried(monkeypatch, tmp_path):
    path = tmp_path / "page.pdf"
    path.write_bytes(_pdf(1))
    calls = {"n": 0}

    def fake(request, timeout=60):
        calls["n"] += 1
        return _Response(400, {"detail": "invalid_request_error page limit"})

    monkeypatch.setattr("app.providers.docai.urlopen", fake)
    with pytest.raises(SarvamCallError) as caught:
        _ocr().extract_text(file_path=str(path), language=None)
    assert calls["n"] == 1
    assert caught.value.officer_message == OCR_TOO_MANY_PAGES


def test_empty_text_is_unreadable(monkeypatch, tmp_path):
    path = tmp_path / "page.jpg"
    path.write_bytes(b"\xff\xd8\xff\xd9")
    calls = {"n": 0}

    def fake(request, timeout=60):
        calls["n"] += 1
        url = request.full_url
        if request.get_method() == "POST":
            return _Response(201, {"job_id": "job-1", "status": "pending", "run_id": "run"})
        if url.endswith("/status"):
            return _Response(
                200,
                {
                    "status": "completed",
                    "usage": {"pages_processed": 1, "pages_failed": 0},
                },
            )
        return _Response(
            200,
            {"documents": [{"pages": [{"page_number": 1, "content": "<p> </p>"}]}]},
        )

    monkeypatch.setattr("app.providers.docai.urlopen", fake)
    with pytest.raises(SarvamCallError) as caught:
        _ocr().extract_text(file_path=str(path), language=None)
    assert caught.value.officer_message == SCAN_UNREADABLE


def test_webp_does_not_call_the_network(monkeypatch):
    def forbid(request, timeout=60):
        raise AssertionError("network")

    monkeypatch.setattr("app.providers.docai.urlopen", forbid)
    with pytest.raises(SarvamCallError) as caught:
        _ocr().extract_text(file_path="scan.webp", language=None)
    assert caught.value.officer_message == OCR_UNSUPPORTED


def test_timeout_after_pending_status(monkeypatch, tmp_path):
    path = tmp_path / "page.pdf"
    path.write_bytes(_pdf(1))
    clock = {"t": 0}
    status_calls = {"n": 0}

    def now():
        clock["t"] += 10
        return clock["t"]

    def fake(request, timeout=60):
        if request.get_method() == "POST":
            return _Response(201, {"job_id": "job-1", "status": "pending", "run_id": "run"})
        status_calls["n"] += 1
        return _Response(200, {"status": "pending", "usage": {}})

    monkeypatch.setattr("app.providers.docai.urlopen", fake)
    ocr = _ocr()
    ocr._now = now
    ocr.timeout_seconds = 25
    with pytest.raises(SarvamCallError) as caught:
        ocr.extract_text(file_path=str(path), language=None)
    assert caught.value.officer_message == OCR_TIMEOUT
    assert status_calls["n"] >= 1


def test_zip_metadata_supplies_boxes_and_external_url_omits_the_key(monkeypatch, tmp_path):
    path = tmp_path / "page.pdf"
    path.write_bytes(_pdf(1))
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr(
            "metadata/page_001.json",
            json.dumps({"blocks": [{"text": "Hello", "bounding_box": [1, 2, 3, 4]}]}),
        )
    download_headers = []

    def fake(request, timeout=60):
        url = request.full_url
        if request.get_method() == "POST":
            assert b'name="language"' in request.data
            assert b"te-IN" in request.data
            assert b'name="model"' not in request.data
            return _Response(201, {"job_id": "job-1", "status": "pending", "run_id": "run"})
        if url.endswith("/status"):
            return _Response(
                200,
                {"status": "completed", "usage": {"pages_processed": 1, "pages_failed": 0}},
            )
        if "/results" in url:
            return _Response(
                200,
                {
                    "documents": [{"pages": [{"page_number": 1, "content": "<p>Hello there</p>"}]}],
                    "usage": {"pages_processed": 1, "pages_failed": 0},
                },
            )
        if url.endswith("/download-url"):
            return _Response(200, {"method": "GET", "url": "https://files.example/out.zip"})
        download_headers.append({key.lower(): value for key, value in request.header_items()})
        return _Response(200, archive.getvalue())

    monkeypatch.setattr("app.providers.docai.urlopen", fake)
    ocr = _ocr(sarvam_ocr_model="sarvam-vision")
    result = ocr.extract_text(file_path=str(path), language="te-IN")
    assert result.raw["positions"] == "boxes"
    assert result.spans[0]["box"] == [1, 2, 3, 4]
    assert result.spans[0]["page"] == 1
    assert "Hello" in result.text
    assert download_headers
    assert "api-subscription-key" not in download_headers[0]
    assert "authorization" not in download_headers[0]


def test_zip_results_body_is_read(monkeypatch, tmp_path):
    path = tmp_path / "page.jpg"
    path.write_bytes(b"\xff\xd8\xff\xd9")
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr(
            "metadata/page_001.json",
            json.dumps({"blocks": [{"text": "Suresh Kumar", "bounding_box": [1, 2, 3, 4]}]}),
        )

    def fake(request, timeout=60):
        url = request.full_url
        if request.get_method() == "POST":
            assert b'name="model"' not in request.data
            return _Response(201, {"job_id": "job-1", "status": "pending"})
        if url.endswith("/status"):
            return _Response(200, {"status": "completed", "usage": {"pages_processed": 1}})
        if "/results" in url:
            return _Response(200, archive.getvalue())
        return _Response(404, {})

    monkeypatch.setattr("app.providers.docai.urlopen", fake)
    result = _ocr(sarvam_ocr_model="sarvam-vision").extract_text(file_path=str(path), language=None)
    assert "Suresh Kumar" in result.text
    assert result.spans[0]["box"] == [1, 2, 3, 4]


def test_gzip_results_body_is_read(monkeypatch, tmp_path):
    path = tmp_path / "page.jpg"
    path.write_bytes(b"\xff\xd8\xff\xd9")
    payload = {
        "type": "digitise",
        "documents": [
            {"pages": [{"page_number": 1, "content": "<p>Suresh Kumar</p>"}]},
        ],
        "status": "completed",
    }
    packed = gzip.compress(json.dumps(payload).encode())

    def fake(request, timeout=60):
        url = request.full_url
        if request.get_method() == "POST":
            return _Response(201, {"job_id": "job-1", "status": "pending"})
        if url.endswith("/status"):
            return _Response(200, {"status": "completed", "usage": {"pages_processed": 1}})
        if "/results" in url:
            return _Response(200, packed)
        return _Response(404, {})

    monkeypatch.setattr("app.providers.docai.urlopen", fake)
    result = _ocr().extract_text(file_path=str(path), language=None)
    assert "Suresh Kumar" in result.text


def test_download_on_the_sarvam_host_sends_the_key(monkeypatch, tmp_path):
    path = tmp_path / "page.pdf"
    path.write_bytes(_pdf(1))
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("metadata/page_001.json", json.dumps({"blocks": []}))
    seen = {}

    def fake(request, timeout=60):
        url = request.full_url
        if request.get_method() == "POST":
            return _Response(201, {"job_id": "job-1", "status": "pending", "run_id": "run"})
        if url.endswith("/status"):
            return _Response(200, {"status": "completed", "usage": {"pages_processed": 1}})
        if "/results" in url:
            return _Response(
                200,
                {"documents": [{"pages": [{"page_number": 1, "content": "Hello"}]}]},
            )
        if url.endswith("/download-url"):
            return _Response(200, {"url": "https://api.sarvam.ai/files/out.zip"})
        seen.update({key.lower(): value for key, value in request.header_items()})
        return _Response(200, archive.getvalue())

    monkeypatch.setattr("app.providers.docai.urlopen", fake)
    result = _ocr().extract_text(file_path=str(path), language=None)
    assert seen["api-subscription-key"] == SECRET
    assert result.raw["positions"] == "page_only"
