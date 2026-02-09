import json
from bson import ObjectId
from pymongo import MongoClient
import pyarrow as pa
import pyarrow.parquet as pq
from google.cloud import storage
from io import BytesIO

MONGO_URI = "mongodb://localhost:27017"
DB_NAME = "glamiradb"
COLLECTION = "main_collection"
BATCH_SIZE = 200000

GCS_BUCKET = "data-lake-prj6"
GCS_PREFIX = "raw/main_collection/"

# ------------------------------------------
# TYPE CAST helpers
# ------------------------------------------
def cast_value(val, arrow_type):
    if val is None:
        return None

    if pa.types.is_string(arrow_type):
        return str(val)

    if pa.types.is_boolean(arrow_type):
        return bool(val)

    if pa.types.is_int64(arrow_type):
        try:
            return int(val)
        except:
            return None

    if pa.types.is_float64(arrow_type):
        try:
            return float(val)
        except:
            return None
        
    if pa.types.is_binary(arrow_type):
        if isinstance(val, bytes):
            return val
        return str(val).encode("utf-8", errors="ignore")

    return val


# ------------------------------------------
# CLEAN doc to match schema
# ------------------------------------------
def clean_with_schema(doc, schema: pa.Schema):
    out = {}
    for field in schema:
        name = field.name
        t = field.type

        if name not in doc:
            out[name] = None
            continue

        v = doc[name]

        if pa.types.is_list(t):
            elem_t = t.value_type
            if isinstance(v, list):
                out[name] = [
                    clean_with_schema(x, elem_t) if pa.types.is_struct(elem_t) else cast_value(x, elem_t)
                    for x in v
                ]
            else:
                out[name] = None

        elif pa.types.is_struct(t):
            if isinstance(v, dict):
                out[name] = clean_with_schema(v, t)
            else:
                out[name] = None

        else:
            if isinstance(v, ObjectId):
                v = str(v)
            out[name] = cast_value(v, t)

    return out

# ------------------------------------------
# Load BQ schema → Arrow
# ------------------------------------------
def load_bq_schema(path="schema-bq.json"):
    with open(path, "r") as f:
        bq = json.load(f)

    def convert_field(f):
        name = f["name"]
        bq_type = f["type"]
        mode = f.get("mode", "NULLABLE")
        sub_fields = f.get("fields", None)

        # map data types
        if bq_type == "STRING":
            t = pa.string()
        elif bq_type == "INTEGER":
            t = pa.int64()
        elif bq_type == "FLOAT":
            t = pa.float64()
        elif bq_type == "BOOLEAN":
            t = pa.bool_()
        elif bq_type == "BYTES":
            t = pa.binary()
        elif bq_type == "RECORD":
            children = [convert_field(sf)[0] for sf in sub_fields]
            t = pa.struct(children)
        else:
            t = pa.string()

        # mode → list
        if mode == "REPEATED":
            t = pa.list_(t)

        # always allow nullable for raw layer
        nullable = True

        return pa.field(name, t, nullable=nullable), mode

    arrow_fields = [convert_field(f)[0] for f in bq]
    return pa.schema(arrow_fields)


# ------------------------------------------
# Upload Parquet buffer → GCS
# ------------------------------------------
def upload_buffer_to_gcs(buf: BytesIO, remote_path: str):
    client = storage.Client()
    bucket = client.bucket(GCS_BUCKET)
    blob = bucket.blob(remote_path)
    blob.upload_from_string(buf.getvalue(), content_type="application/octet-stream")
    print(f"✔ uploaded → gs://{GCS_BUCKET}/{remote_path}")


# ------------------------------------------
# Write Parquet batch → GCS
# ------------------------------------------
def write_parquet_stream(batch, schema, batch_id):
    cleaned = [clean_with_schema(doc, schema) for doc in batch]

    table = pa.Table.from_pylist(cleaned, schema=schema)

    buf = BytesIO()
    pq.write_table(table, buf)

    remote = f"{GCS_PREFIX}mongo_export_{batch_id:05d}.parquet"
    upload_buffer_to_gcs(buf, remote)

# ------------------------------------------
# MAIN
# ------------------------------------------
def main():
    client = MongoClient(MONGO_URI)
    collection = client[DB_NAME][COLLECTION]

    arrow_schema = load_bq_schema()

    cursor = collection.find({})
    batch = []
    batch_id = 1

    for doc in cursor:
        batch.append(doc)
        if len(batch) >= BATCH_SIZE:
            write_parquet_stream(batch, arrow_schema, batch_id)
            batch = []
            batch_id += 1

    if batch:
        write_parquet_stream(batch, arrow_schema, batch_id)

    print("DONE: all data exported to GCS")


if __name__ == "__main__":
    main()


