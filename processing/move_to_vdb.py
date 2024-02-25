import json
import logging
from processing.uspto import list_folders_in_blob

from vdb.mongodb import insert_or_replace_document


def download_and_upsert(blob_name, container_client, buffer_name="files_inserted.txt"):
    blob = container_client.download_blob(blob_name).readall()
    blob_str = blob.decode("utf-8")

    blob_json = json.loads(blob_str)[0]

    is_pending = blob_json["metadata"]["application_status"] == "pending"

    try:
        res = insert_or_replace_document(blob_json, is_pending)
        if res == True:
            with open(buffer_name, "a") as f:
                f.write(
                    blob_name + "," + blob_json["metadata"]["application_status"] + "\n"
                )
    except Exception as e:
        logging.error(f"Error inserting document {blob_name}: {e}")


def download_and_upsert(buffer_name="files_inserted.txt", how_many=-1):
    client, container_name, container_client = list_folders_in_blob()
    blobs = container_client.list_blobs()
    n = 0

    for blob in blobs:
        if n == how_many:
            break
        n += 1
        # with open(buffer_name, "r") as f:
        #     processed = f.readlines()

        download_and_upsert(blob.name, container_client, buffer_name)
