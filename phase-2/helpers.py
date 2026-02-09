import json
import datetime
from bson import ObjectId
from google.cloud import storage


def clean_json(o):
    if isinstance(o, ObjectId):
        return str(o)
    if isinstance(o, datetime.datetime):
        return o.isoformat()
    if isinstance(o, bytes):
        return o.decode("utf-8", errors="ignore")
    if isinstance(o, list):
        return [clean_json(x) for x in o]
    if isinstance(o, dict):
        return {k: clean_json(v) for k, v in o.items()}
    return o


def upload_jsonl(lines, bucket, remote_path):
    client = storage.Client()
    b = client.bucket(bucket)
    blob = b.blob(remote_path)

    out = "".join(x + "\n" for x in lines)
    blob.upload_from_string(out.encode("utf-8"), content_type="application/json")

    print(f"✔ uploaded → gs://{bucket}/{remote_path}")