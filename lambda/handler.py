"""AWS Lambda handler: map legacy contracts dropped into S3.

Triggered by S3 ObjectCreated events. Downloads the contract, runs the mapping
pipeline, and uploads the generated BIAN OpenAPI spec to `output/` in S3_BUCKET.
"""

import logging
import tempfile
import urllib.parse
from pathlib import Path

import boto3
import yaml

from bian_rag.config import settings
from bian_rag.pipeline import MappingPipeline

logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
logger = logging.getLogger("bian_rag.lambda")

s3 = boto3.client("s3", region_name=settings.aws_region)
pipeline = MappingPipeline()


def handler(event: dict, context) -> dict:
    results = []
    for record in event.get("Records", []):
        bucket = record["s3"]["bucket"]["name"]
        key = urllib.parse.unquote_plus(record["s3"]["object"]["key"])
        if key.startswith("output/"):
            continue  # don't reprocess our own output

        logger.info("Processing s3://%s/%s", bucket, key)
        with tempfile.TemporaryDirectory() as tmpdir:
            local_path = Path(tmpdir) / Path(key).name
            s3.download_file(bucket, key, str(local_path))

            result = pipeline.run(local_path)
            if result.mapped_count == 0:
                logger.error("No endpoints mapped for %s — skipping upload", key)
                results.append({"key": key, "status": "failed"})
                continue

            spec = pipeline.generator.generate(result.endpoint_mappings, title=local_path.stem)
            output_key = f"output/bian_{local_path.stem}.yaml"
            s3.put_object(
                Bucket=settings.s3_bucket,
                Key=output_key,
                Body=yaml.safe_dump(spec, sort_keys=False).encode(),
                ContentType="application/yaml",
            )
            logger.info("Spec uploaded to s3://%s/%s", settings.s3_bucket, output_key)
            results.append(
                {
                    "key": key,
                    "status": "ok",
                    "mapped": result.mapped_count,
                    "total": len(result.endpoint_mappings),
                    "output": output_key,
                }
            )
    return {"results": results}
