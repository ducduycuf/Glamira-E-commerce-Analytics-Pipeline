Process steps:
1. export file schema from mongodbcompass
--> upload to VM

2. write script to convert files and load to gcs using auto-detect:
- main_collection to parquet (convert based on the schema file)
- ip_locations to jsonl
- product_collection to jsonl
   
3. auto detect when loading to bigquery