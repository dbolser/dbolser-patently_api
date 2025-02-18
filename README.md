# patently_api:
Scripts for downloading patents from uspto, creating embeddings and keywords and uploading them to a database.

## Installation:
- pip install -r requirements.txt
- activate
- .env File with the following keys:
    AZURE_STORAGE_CONNECTION_STRING =  
    AZURE_STORAGE_CONTAINER = 'usptodev'
    OPENAI_API_KEY = 
    OPENAI_AZURE_ENDPOINT = 
    AZ_POSTGRES_DB = 'patents'
    AZ_POSTGRES_USER = 'patentlyAdmin'
    AZ_POSTGRES_HOST = 'patentlyv1-pg.postgres.database.azure.com'
    AZ_POSTGRES_PORT = '5432'
    AZ_POSTGRES_PASSWORD = 
    OPENAPI_MODEL = 'gpt35'
    OPENAPI_API_VERION = '2024-10-21'

## Usage:
### Download patents to blob
- runner.py downloads patents mentioned in grants.txt and downloads all zips which are not yet in processed.txt
 - embeddings are created.


## Upload patents to database
- qdrantRunner.py downloads patents from blob creates keywords[] and uploads them to a database (monogdb, postgresql, qdrant are supported)
- if a patent is pending then it is only uploaded to the db in case it does not exist in the db.
 - Todos:
  - move keyword processing to downloader
  - debug, why sometimes keywords are not created


