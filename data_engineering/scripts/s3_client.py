import os
from pathlib import Path

import boto3
from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parents[2]

load_dotenv(ROOT_DIR / ".env")


AWS_REGION = os.getenv(
    "AWS_REGION",
    "ap-south-1"
)

BUCKET_NAME = os.getenv("S3_BUCKET_NAME")


def get_s3_client():

    if not BUCKET_NAME:
        raise RuntimeError(
            "S3_BUCKET_NAME is not configured"
        )

    session = boto3.Session(
        region_name=AWS_REGION
    )

    return session.client("s3")


def upload_file(local_path, object_key):

    client = get_s3_client()

    client.upload_file(
        str(local_path),
        BUCKET_NAME,
        object_key
    )

    uri = f"s3://{BUCKET_NAME}/{object_key}"

    print(f"Uploaded: {uri}")

    return uri


def list_objects(prefix=""):

    client = get_s3_client()

    paginator = client.get_paginator(
        "list_objects_v2"
    )

    objects = []

    for page in paginator.paginate(
        Bucket=BUCKET_NAME,
        Prefix=prefix
    ):

        for item in page.get("Contents", []):

            objects.append({
                "key": item["Key"],
                "size": item["Size"],
                "last_modified": (
                    item["LastModified"].isoformat()
                )
            })

    return objects

