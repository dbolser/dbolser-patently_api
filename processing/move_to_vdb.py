import json
import logging
from ai.keyphrase_extractors import extract_keywords_with_gpt
from processing.uspto import list_folders_in_blob
# from vdb.qdrant import add_or_ignore, add_results_to_qdrant
# from vdb.mongodb import insert_or_replace_document_mongodb
from vdb.postgresql import insert_or_replace_document_pg



def download_and_upsert(blob_name, container_client, buffer_name="files_inserted.txt", extract_keywords = True ):
    blob = container_client.download_blob(blob_name).readall()
    blob_str = blob.decode("utf-8")

    blob_json = json.loads(blob_str)[0]

    is_pending = blob_json["metadata"]["application_status"] == "pending"

    abstract = blob_json['metadata']['abstract']
    keywords = blob_json['metadata'].get("keywords", []) 

    if extract_keywords and not len(keywords) > 0 :
        if len(abstract):
            keywords = extract_keywords_with_gpt( abstract[0])

        else:
            keywords = []
        
        j = {'id': blob_json['_id'], "keywords": keywords }
        jString = json.dumps(j)

        with open('keywords.txt', 'a') as f:
            f.write(jString + "\n")   

        blob_json['metadata']['keywords'] = keywords 

    try:
        # mongodb: res = insert_or_replace_document_mongodb(blob_json, is_pending)
        # qudrant res = add_or_ignore( blob_json, is_pending )
        res = insert_or_replace_document_pg(blob_json, is_pending)

        if res == True:
            with open(buffer_name, "a") as f:
                f.write(
                    blob_name + "\n"
                )

        if res == False:
            with open("error_" + buffer_name, "a") as f:
                f.write(
                    blob_name  + "\n"
                )
    except Exception as e:
        logging.error(f"Error inserting document {blob_name}: {e}")
        with open("error_" + buffer_name, "a") as f:
            f.write(
                blob_name +  "\n"
            )    
        with open("error_messages.txt", "a") as f:
            f.write(
                str(e) + "\n"
            )                   


def run(buffer_name="files_inserted_qdrant.txt", how_many=-1, MIN = 0):
    client, container_name, container_client = list_folders_in_blob()
    blobs = container_client.list_blobs()
    n = 0
    
    for blob in blobs:
        if n == how_many:
            return 
        n += 1
        if n % 10000 == 0:
            print(n)
        if n >= MIN:        
            with open(buffer_name, 'r') as f:
                processed = f.readlines()

            with open('qdrant_started.txt', 'r') as f:
                started = f.readlines()            

            excl = [ x.strip() for x in processed ] + [ x.strip() for x in started ]
            if blob.name not in excl:
                if n % 1000 == 0:
                    print(' * * * * * * * ' + str(n) + " * * * * * * * ")
                    
                if n == how_many:
                    break
                n += 1
                # with open(buffer_name, "r") as f:
                #     processed = f.readlines()
                with open('vdb_started.txt', 'a') as f:
                    f.write(blob.name.strip() + "\n")               
                download_and_upsert(blob.name, container_client, buffer_name)
