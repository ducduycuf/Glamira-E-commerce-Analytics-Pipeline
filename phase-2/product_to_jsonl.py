from pymongo import MongoClient
import json
from helpers import clean_json, upload_jsonl

MONGO_URI = "mongodb://localhost:27017"
DB = "glamiradb"
COLL = "product_collection"

BUCKET = "data-lake-prj6"
PREFIX = "raw/product_collection/"
BATCH = 200_000


def main():
    client = MongoClient(MONGO_URI)
    coll = client[DB][COLL]

    print("⚙ exporting product_collection...")

    cursor = coll.find({})
    batch = []
    idx = 1

    for doc in cursor:
        doc = clean_json(doc)
        batch.append(json.dumps(doc, ensure_ascii=False))

        if len(batch) >= BATCH:
            name = f"{PREFIX}product_{idx:05d}.jsonl"
            upload_jsonl(batch, BUCKET, name)
            batch = []
            idx += 1

    if batch:
        name = f"{PREFIX}product_{idx:05d}.jsonl"
        upload_jsonl(batch, BUCKET, name)

    print("✔ DONE product_collection")

if __name__ == "__main__":
    main()