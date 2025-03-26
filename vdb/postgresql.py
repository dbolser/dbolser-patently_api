import json
import psycopg2
from psycopg2 import sql
from dotenv import load_dotenv
import logging
import os
import time

load_dotenv()

# Load PostgreSQL connection details
pg_conn_params = {
    "dbname": os.getenv("AZ_POSTGRES_DB"),
    "user": os.getenv("AZ_POSTGRES_USER"),
    "password": os.getenv("AZ_POSTGRES_PASSWORD"),
    "host": os.getenv("AZ_POSTGRES_HOST"),
    "port": os.getenv("AZ_POSTGRES_PORT"),
}

# Establish database connection
def get_connection():
    return psycopg2.connect(**pg_conn_params)

def insert_or_replace_document_pg(blob_json: dict, is_pending: bool, fname, verbose=False):
    document_id = blob_json.get("_id")
    if document_id is None:
        logging.error("The provided document does not have an '_id' field.")
        return False
    
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        # Check if document exists
        cursor.execute("SELECT EXISTS(SELECT 1 FROM patents WHERE _id = %s);", (document_id,))
        exists = cursor.fetchone()[0]
        
        if exists and is_pending:
            if verbose:
                logging.info(f"Document {document_id} exists and is_pending is True. Skipping update.")
            cursor.close()
            conn.close()
            return False

        # Define the SQL query
        query = sql.SQL(
            """
            INSERT INTO patents (
                _id, path, values, metadata_publication_title, metadata_publication_number, 
                metadata_publication_date, metadata_grant_date, metadata_application_number, 
                metadata_application_type, metadata_application_date, metadata_application_status, 
                metadata_patent_office, metadata_authors, metadata_organizations, metadata_attorneys, 
                metadata_attorney_organizations, metadata_sections, metadata_section_classes, 
                metadata_section_class_subclasses, metadata_section_class_subclass_groups, 
                metadata_abstract, metadata_descriptions, metadata_claims, metadata_keywords
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (_id) DO UPDATE SET
                path = EXCLUDED.path,
                values = EXCLUDED.values,
                metadata_publication_title = EXCLUDED.metadata_publication_title,
                metadata_publication_number = EXCLUDED.metadata_publication_number,
                metadata_publication_date = EXCLUDED.metadata_publication_date,
                metadata_grant_date = EXCLUDED.metadata_grant_date,
                metadata_application_number = EXCLUDED.metadata_application_number,
                metadata_application_type = EXCLUDED.metadata_application_type,
                metadata_application_date = EXCLUDED.metadata_application_date,
                metadata_application_status = EXCLUDED.metadata_application_status,
                metadata_patent_office = EXCLUDED.metadata_patent_office,
                metadata_authors = EXCLUDED.metadata_authors,
                metadata_organizations = EXCLUDED.metadata_organizations,
                metadata_attorneys = EXCLUDED.metadata_attorneys,
                metadata_attorney_organizations = EXCLUDED.metadata_attorney_organizations,
                metadata_sections = EXCLUDED.metadata_sections,
                metadata_section_classes = EXCLUDED.metadata_section_classes,
                metadata_section_class_subclasses = EXCLUDED.metadata_section_class_subclasses,
                metadata_section_class_subclass_groups = EXCLUDED.metadata_section_class_subclass_groups,
                metadata_abstract = EXCLUDED.metadata_abstract,
                metadata_descriptions = EXCLUDED.metadata_descriptions,
                metadata_claims = EXCLUDED.metadata_claims,
                metadata_keywords = EXCLUDED.metadata_keywords;
            """
        )
        metadata = blob_json.get("metadata", {})

        # Convert values list properly for float8[]
        values_list = blob_json.get("values")
        values_array = values_list if isinstance(values_list, list) else None
        
        metadata_grant_date = metadata.get("grant_date")
        if metadata_grant_date == "None":
            metadata_grant_date = None
        
        keywords_array = metadata.get("keywords")
        if not isinstance(keywords_array, list):
            keywords_array = None  # Ensure it's None if missing or not a list
        else:
            keywords_array = "{" + ",".join(f'"{x}"' for x in keywords_array) + "}" if keywords_array else None  

        values = (
            blob_json.get("_id"), 
            blob_json.get("path"), 
            values_array,  # Directly insert float8[]
            metadata.get("publication_title"), 
            metadata.get("publication_number"),
            metadata.get("publication_date"), 
            metadata_grant_date,
            metadata.get("application_number"), 
            metadata.get("application_type"),
            metadata.get("application_date"), 
            metadata.get("application_status"),
            metadata.get("patent_office"), 
            metadata.get("authors"),
            metadata.get("organizations"), 
            metadata.get("attorneys"),
            metadata.get("attorney_organizations"), 
            metadata.get("sections"),
            metadata.get("section_classes"), 
            metadata.get("section_class_subclasses"),
            metadata.get("section_class_subclass_groups"), 
            metadata.get("abstract"),
            metadata.get("descriptions"), 
            metadata.get("claims"),
            keywords_array
        )

        cursor.execute(query, values)
        conn.commit()
        cursor.close()
        conn.close()

        if verbose:
            logging.info(f"{document_id} inserted or updated document (is_pending:{is_pending})")
        return True
    
    except Exception as e:
        msg = f"{time.strftime('%Y-%m-%d %H:%M:%S', time.time)}:{fname}: Error inserting or updating document with _id {document_id}: {e}"
        logging.error(msg)
        with open("error_messages_pg.txt", "a") as f:
            f.write(msg + "\n")
        return False
