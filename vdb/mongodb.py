import json

from pymongo.mongo_client import MongoClient
from pymongo.server_api import ServerApi
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError
from dotenv import load_dotenv
import logging
import os


load_dotenv()

uri = os.getenv("MONGODB_CONNECTION_STRING")

# Create a new client and connect to the server
# Send a ping to confirm a successful connection
client = MongoClient(uri, server_api=ServerApi("1"))

# Select the database and collection
db = client.patentlydb
collection = db.uspto


def insert_or_replace_document_mongodb(blob_json: dict, is_pending: bool, verbose = False ):
    # Check if the _id exists in the collection
    document_id = blob_json.get("_id")
    if document_id is not None:
        existing_document = collection.find_one({"_id": document_id})

        if existing_document:
            # If _id exists and is_pending is False, replace the old entry
            if not is_pending:
                try:
                    collection.replace_one({"_id": document_id}, blob_json)
                    if verbose:
                        logging.info("inserted")
                    return True
                except Exception as e:
                    logging.error(
                        f"Error replacing document with _id {document_id}: {e}"
                    )
                    with open("error_messages.txt", "a") as f:
                        f.write(
                            str(e) + "\n"
                        )                       
            else:
                # If _id exists and is_pending is True, skip
                return False
        else:
            # If _id does not exist, insert the new document
            try:
                collection.insert_one(blob_json)
                if verbose:
                    logging.info("inserted")
                return True
            except Exception as e:
                logging.error(
                    f"Error inserting document with _id {document_id}:" + str(e)
                )                    
                with open("error_messages.txt", "a") as f:
                        f.write(
                            str(e) + "\n"
                        )   
                return False
            
    else:
        logging.error("The provided document does not have an '_id' field.")

    return False
