import yaml

from bian_rag.generator import BIANOpenAPIGenerator
from bian_rag.models import BIANMapping, EndpointMapping, LegacyEndpoint


def make_mapping(qualifier: str, path: str, method: str = "POST") -> EndpointMapping:
    return EndpointMapping(
        endpoint=LegacyEndpoint(method=method, path="/LEGACY", summary="Legacy op"),
        mapping=BIANMapping(
            service_domain="LoanProcessing",
            behavior_qualifier=qualifier,
            confidence=0.9,
            bian_path=path,
            reasoning="test",
        ),
    )


def test_generates_openapi_3_spec():
    gen = BIANOpenAPIGenerator()
    spec = gen.generate(
        [make_mapping("Initiation", "/loan-processing/loan-application/{loanApplicationId}/initiation")],
        title="legacy_loan_api",
    )
    assert spec["openapi"] == "3.0.3"
    assert "BIAN" in spec["info"]["title"]
    assert "/loan-processing/loan-application/{loanApplicationId}/initiation" in spec["paths"]


def test_behavior_qualifier_maps_to_http_method():
    gen = BIANOpenAPIGenerator()
    spec = gen.generate(
        [
            make_mapping("Initiation", "/d/initiation"),
            make_mapping("Retrieval", "/d/retrieval", method="GET"),
            make_mapping("Update", "/d/update", method="PUT"),
        ],
        title="t",
    )
    assert "post" in spec["paths"]["/d/initiation"]
    assert "get" in spec["paths"]["/d/retrieval"]
    assert "put" in spec["paths"]["/d/update"]


def test_path_params_become_parameters():
    gen = BIANOpenAPIGenerator()
    spec = gen.generate(
        [make_mapping("Retrieval", "/loan-processing/{loanApplicationId}/retrieval", method="GET")],
        title="t",
    )
    op = spec["paths"]["/loan-processing/{loanApplicationId}/retrieval"]["get"]
    assert op["parameters"] == [
        {"name": "loanApplicationId", "in": "path", "required": True, "schema": {"type": "string"}}
    ]


def test_post_gets_request_body_and_schema_ref():
    gen = BIANOpenAPIGenerator()
    spec = gen.generate([make_mapping("Initiation", "/d/initiation")], title="t")
    op = spec["paths"]["/d/initiation"]["post"]
    ref = op["requestBody"]["content"]["application/json"]["schema"]["$ref"]
    schema_name = ref.rsplit("/", 1)[-1]
    assert schema_name in spec["components"]["schemas"]


def test_legacy_object_schema_is_reused():
    em = make_mapping("Initiation", "/d/initiation")
    em.endpoint.request_schema = {
        "type": "object",
        "properties": {"CUST_ID": {"type": "string"}},
    }
    spec = BIANOpenAPIGenerator().generate([em], title="t")
    schema = next(iter(spec["components"]["schemas"].values()))
    assert "CUST_ID" in schema["properties"]


def test_unmapped_endpoints_are_skipped():
    em = EndpointMapping(endpoint=LegacyEndpoint(method="GET", path="/X"))
    spec = BIANOpenAPIGenerator().generate([em], title="t")
    assert spec["paths"] == {}


def test_write_produces_valid_yaml(tmp_path):
    gen = BIANOpenAPIGenerator()
    spec = gen.generate([make_mapping("Initiation", "/d/initiation")], title="t")
    out = gen.write(spec, tmp_path / "out" / "spec.yaml")
    assert out.exists()
    assert yaml.safe_load(out.read_text())["openapi"] == "3.0.3"
