import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from bian_rag.mapper import BIANMapper, _default_bian_path
from bian_rag.models import BIANCandidate, BIANServiceDomain, LegacyEndpoint


def make_client(response_text: str) -> MagicMock:
    """Fake AnthropicBedrock client whose messages.create returns the given text."""
    client = MagicMock()
    client.messages.create.return_value = SimpleNamespace(
        content=[SimpleNamespace(type="text", text=response_text)]
    )
    return client


@pytest.fixture
def endpoint():
    return LegacyEndpoint(
        method="POST",
        path="/LOAN_APP_PROC",
        summary="Process a new loan application",
    )


@pytest.fixture
def candidates():
    return [
        BIANCandidate(
            domain=BIANServiceDomain(name="LoanProcessing", description="Loan processing"),
            score=0.91,
        ),
        BIANCandidate(
            domain=BIANServiceDomain(name="CustomerOffer", description="Customer offers"),
            score=0.74,
        ),
    ]


VALID_RESPONSE = json.dumps(
    {
        "service_domain": "LoanProcessing",
        "behavior_qualifier": "Initiation",
        "confidence": 0.94,
        "bian_path": "/loan-processing/loan-application/{loanApplicationId}/initiation",
        "reasoning": "The endpoint submits a new loan application.",
    }
)


def test_maps_endpoint(endpoint, candidates):
    mapper = BIANMapper(client=make_client(VALID_RESPONSE), model_id="test-model")
    mapping = mapper.map_endpoint(endpoint, candidates)

    assert mapping.service_domain == "LoanProcessing"
    assert mapping.behavior_qualifier == "Initiation"
    assert mapping.confidence == 0.94
    assert mapping.bian_path.startswith("/loan-processing/")


def test_prompt_includes_endpoint_and_candidates(endpoint, candidates):
    client = make_client(VALID_RESPONSE)
    BIANMapper(client=client, model_id="test-model").map_endpoint(endpoint, candidates)

    call = client.messages.create.call_args
    assert call.kwargs["model"] == "test-model"
    prompt = call.kwargs["messages"][0]["content"]
    assert "POST /LOAN_APP_PROC" in prompt
    assert "LoanProcessing" in prompt
    assert "CustomerOffer" in prompt


def test_parses_json_wrapped_in_prose(endpoint, candidates):
    text = f"Here is the mapping:\n```json\n{VALID_RESPONSE}\n```"
    mapper = BIANMapper(client=make_client(text), model_id="test-model")
    mapping = mapper.map_endpoint(endpoint, candidates)
    assert mapping.service_domain == "LoanProcessing"


def test_confidence_is_clamped(endpoint, candidates):
    data = json.loads(VALID_RESPONSE)
    data["confidence"] = 1.7
    mapper = BIANMapper(client=make_client(json.dumps(data)), model_id="test-model")
    assert mapper.map_endpoint(endpoint, candidates).confidence == 1.0


def test_missing_bian_path_gets_default(endpoint, candidates):
    data = json.loads(VALID_RESPONSE)
    data.pop("bian_path")
    mapper = BIANMapper(client=make_client(json.dumps(data)), model_id="test-model")
    mapping = mapper.map_endpoint(endpoint, candidates)
    assert mapping.bian_path == "/loan-processing/initiation"


def test_no_json_raises(endpoint, candidates):
    mapper = BIANMapper(client=make_client("I cannot map this."), model_id="test-model")
    with pytest.raises(ValueError, match="no JSON mapping"):
        mapper.map_endpoint(endpoint, candidates)


def test_default_bian_path_kebab_cases_names():
    assert _default_bian_path("LoanProcessing", "Initiation") == "/loan-processing/initiation"
    assert _default_bian_path("CustomerCurrentAccount", "Retrieval") == (
        "/customer-current-account/retrieval"
    )
