import os
from dotenv import load_dotenv
import logging

logging.basicConfig(level=logging.ERROR)
load_dotenv()
azure_connection_string = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
#print(f"AZURE_STORAGE_CONNECTION_STRING: {azure_connection_string}")

from processing.uspto import process_single_file

if __name__ == "__main__":
    with open("grants.txt", "r") as f:
        queue = f.readlines()


    for url in queue:

        with open("processed.txt", "r") as f:
            processed = f.readlines()

        with open('started.txt', "r") as f:
            started = f.readlines()

        if url.strip() in [ x.strip() for x in processed ]:
            print('Skipping ' + url )

        # elif url.strip() in [ x.strip() for x in started ]:
        #     print('Skipping ' + url )

        else:
            logging.error(f"Processing {url.strip()}")

            with open("started.txt", "a") as f:
                f.write(url.strip() + "\n")

            process_single_file(url.strip(), origin="remote")
            processed.append(url.strip())

            with open("processed.txt", "a") as f:
                f.write(url.strip() + "\n")
