# BIAN Agentic API Mapper

Automatically discover, map, and rewrite legacy banking APIs into **BIAN-compliant OpenAPI 3.0 contracts** using Amazon Bedrock (Claude) + RAG (OpenSearch).

> Companion demo for the blog post: *Intelligent API Discovery & Mapping with Agentic AI + RAG (BIAN-Aligned)*

---

## Architecture

```
Legacy API Contract (YAML/JSON/PDF)
        │
        ▼
   LegacyAPIParser
        │  parse & normalise
        ▼
   BIANRetriever  ◄──── Amazon OpenSearch (BIAN vector index)
        │  top-K candidates
        ▼
   BIANMapper  ◄──────── Amazon Bedrock (Claude 3)
        │  BIAN mapping + confidence
        ▼
   BIANOpenAPIGenerator
        │  OpenAPI 3.0 spec
        ▼
   Amazon S3 / API Gateway
```

## Quick Start

### 1. Prerequisites

- Python 3.11+
- AWS account with **Amazon Bedrock** enabled (request Claude 3 access in the console)
- **Amazon OpenSearch** (managed cluster or Serverless collection)
- AWS CLI configured (`aws configure`)

### 2. Install

```bash
git clone https://github.com/your-org/bian-agentic-api-mapper
cd bian-agentic-api-mapper
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Configure

```bash
cp .env.example .env
# Edit .env — set OPENSEARCH_HOST, AWS region, Bedrock model IDs
```

### 4. Index BIAN Standards

This populates the OpenSearch RAG index with 12 core BIAN Service Domains (extend `data/bian/service_domains.json` with the full BIAN v13 catalogue for production).

```bash
python -m bian_rag.indexer
```

Expected output:
```
✅ Successfully indexed 12 BIAN service domains.
```

### 5. Run the Mapping Pipeline

```bash
python -m bian_rag.pipeline --input data/samples/legacy_loan_api.yaml
```

Expected output:
```
[INFO] Parsing legacy API contract: legacy_loan_api.yaml
[INFO] Extracted 3 endpoints

[INFO] Processing: POST /LOAN_APP_PROC
[INFO] Top candidates: LoanProcessing (0.91), CustomerOffer (0.74), ProductBrokering (0.61)
[INFO] Mapped → LoanProcessing / Initiation (confidence: 0.94)
[INFO] BIAN path: /loan-processing/loan-application/{loanApplicationId}/initiation

[INFO] Processing: GET /LOAN_APP_STAT
[INFO] Mapped → LoanProcessing / Retrieval (confidence: 0.89)

[INFO] Processing: PUT /LOAN_APPROVAL_UPD
[INFO] Mapped → LoanProcessing / Update (confidence: 0.88)

[SUCCESS] Mapped 3/3 endpoints in 4.2s
[SUCCESS] OpenAPI spec saved to: output/bian_legacy_loan_api.yaml
```

### 6. Run as an API Server

```bash
uvicorn bian_rag.api:app --reload --port 8000
```

Then upload a contract via curl:

```bash
curl -X POST http://localhost:8000/map \
  -F "file=@data/samples/legacy_loan_api.yaml"
```

Or open the interactive Swagger UI at: http://localhost:8000/docs

### Observability Dashboard

Every pipeline run — whether triggered via the CLI, the API, or the Lambda S3 trigger —
is logged to `output/runs.jsonl`. A single-pane-of-glass dashboard reads this log:

```
http://localhost:8000/dashboard
```

It shows total runs, mapped/unmapped counts, average confidence, a breakdown of
mappings by BIAN service domain and behavior qualifier, recent run history, and a
review queue of endpoints that fell below `CONFIDENCE_THRESHOLD`.

Raw data backing the dashboard is also available as JSON:

- `GET /metrics` — aggregated stats across all runs
- `GET /runs` — full run history, most recent first

---

## Project Structure

```
bian-agentic-api-mapper/
├── bian_rag/
│   ├── config.py         # Config from environment variables
│   ├── models.py         # Pydantic data models
│   ├── embedder.py       # Bedrock Titan embeddings
│   ├── indexer.py        # BIAN standards → OpenSearch
│   ├── parser.py         # Legacy contract parser (OpenAPI + PDF)
│   ├── retriever.py      # Semantic search over BIAN index
│   ├── mapper.py         # Bedrock Claude mapping agent
│   ├── generator.py      # BIAN OpenAPI 3.0 spec generator
│   ├── pipeline.py       # End-to-end orchestrator (CLI entrypoint)
│   ├── observability.py  # Run history + metrics for the dashboard
│   ├── api.py            # FastAPI REST interface
│   └── static/
│       └── dashboard.html # Observability dashboard (single pane of glass)
├── lambda/
│   └── handler.py        # AWS Lambda S3-trigger handler
├── data/
│   ├── bian/
│   │   └── service_domains.json   # BIAN service domain definitions (seed data)
│   └── samples/
│       └── legacy_loan_api.yaml   # Sample legacy API contract
├── tests/
│   ├── test_parser.py
│   ├── test_mapper.py
│   ├── test_generator.py
│   ├── test_observability.py
│   └── test_api.py
├── output/               # Generated BIAN OpenAPI specs (git-ignored)
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

---

## Running Tests

```bash
pytest tests/ -v
```

Tests for the mapper and retriever mock AWS calls — no AWS account needed to run the test suite.

---

## Deploying to AWS Lambda

```bash
# Package
zip -r function.zip bian_rag/ lambda/ data/

# Deploy
aws lambda create-function \
  --function-name bian-api-mapper \
  --runtime python3.11 \
  --handler lambda.handler.handler \
  --role arn:aws:iam::YOUR_ACCOUNT:role/bian-mapper-role \
  --zip-file fileb://function.zip \
  --environment Variables="{
    OPENSEARCH_HOST=https://your-cluster.us-east-1.es.amazonaws.com,
    BEDROCK_MODEL_ID=anthropic.claude-3-haiku-20240307-v1:0,
    S3_BUCKET=bian-api-docs
  }"

# Add S3 trigger
aws lambda add-permission \
  --function-name bian-api-mapper \
  --statement-id s3-trigger \
  --action lambda:InvokeFunction \
  --principal s3.amazonaws.com \
  --source-arn arn:aws:s3:::bian-api-docs
```

---

## Extending BIAN Coverage

The seed data in `data/bian/service_domains.json` includes 12 service domains. For full BIAN v13 coverage (350+ domains):

1. Download the BIAN Service Landscape from [bian.org](https://bian.org)
2. Transform the JSON/XML into the schema used in `service_domains.json`
3. Re-run `python -m bian_rag.indexer` to rebuild the vector index

---

## Environment Variables Reference

| Variable | Description | Default |
|---|---|---|
| `AWS_DEFAULT_REGION` | AWS region | `us-east-1` |
| `BEDROCK_MODEL_ID` | Bedrock model for mapping | `anthropic.claude-3-haiku-20240307-v1:0` |
| `BEDROCK_EMBED_MODEL_ID` | Bedrock model for embeddings | `amazon.titan-embed-text-v1` |
| `OPENSEARCH_HOST` | OpenSearch endpoint URL | `http://localhost:9200` |
| `OPENSEARCH_INDEX` | Index name | `bian-standards` |
| `OPENSEARCH_TYPE` | `managed` or `serverless` | `managed` |
| `S3_BUCKET` | S3 bucket for specs | `bian-api-docs` |
| `CONFIDENCE_THRESHOLD` | Min confidence for auto-approval | `0.75` |
| `TOP_K_CANDIDATES` | Number of RAG candidates | `3` |

---

## License

MIT
# bian-agentic-api-mapper
