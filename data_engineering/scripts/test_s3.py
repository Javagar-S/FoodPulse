from .s3_client import (
    get_s3_client,
    list_objects,
    BUCKET_NAME
)


def main():

    client = get_s3_client()

    client.head_bucket(
        Bucket=BUCKET_NAME
    )

    print("AWS S3 connection successful!")
    print(f"Bucket: {BUCKET_NAME}")

    objects = list_objects()

    print(f"Objects found: {len(objects)}")

    for item in objects:
        print(item["key"])


if __name__ == "__main__":
    main()
