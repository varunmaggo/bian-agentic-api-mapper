from pathlib import Path

import pytest

from bian_rag.parser import LegacyAPIParser

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "samples" / "legacy_loan_api.yaml"


@pytest.fixture
def endpoints():
    return LegacyAPIParser().parse(SAMPLE)


def test_extracts_all_endpoints(endpoints):
    assert len(endpoints) == 3
    assert {(e.method, e.path) for e in endpoints} == {
        ("POST", "/LOAN_APP_PROC"),
        ("GET", "/LOAN_APP_STAT"),
        ("PUT", "/LOAN_APPROVAL_UPD"),
    }


def test_extracts_summaries_and_descriptions(endpoints):
    post = next(e for e in endpoints if e.method == "POST")
    assert post.summary == "Process a new loan application"
    assert "underwriting" in post.description


def test_extracts_swagger2_body_schema(endpoints):
    post = next(e for e in endpoints if e.method == "POST")
    assert post.request_schema is not None
    assert "CUST_ID" in post.request_schema["properties"]


def test_extracts_response_schema(endpoints):
    get = next(e for e in endpoints if e.method == "GET")
    assert get.response_schema is not None
    assert "STAT_CD" in get.response_schema["properties"]


def test_search_text_is_descriptive(endpoints):
    get = next(e for e in endpoints if e.method == "GET")
    text = get.to_search_text()
    assert "GET /LOAN_APP_STAT" in text
    assert "status" in text.lower()
    assert "APP_ID" in text


def test_openapi3_request_body(tmp_path):
    spec = """
openapi: 3.0.0
info: {title: t, version: "1"}
paths:
  /things:
    post:
      summary: Create a thing
      requestBody:
        content:
          application/json:
            schema:
              type: object
              properties:
                name: {type: string}
      responses:
        "200":
          description: ok
          content:
            application/json:
              schema:
                type: object
"""
    f = tmp_path / "spec.yaml"
    f.write_text(spec)
    endpoints = LegacyAPIParser().parse(f)
    assert len(endpoints) == 1
    assert endpoints[0].request_schema == {
        "type": "object",
        "properties": {"name": {"type": "string"}},
    }


def test_rejects_unknown_format(tmp_path):
    f = tmp_path / "bad.yaml"
    f.write_text("just: some-yaml")
    with pytest.raises(ValueError, match="Unsupported contract format"):
        LegacyAPIParser().parse(f)
