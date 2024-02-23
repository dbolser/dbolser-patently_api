import os
from dotenv import load_dotenv
import logging

logging.basicConfig(level=logging.ERROR)
load_dotenv()

from processing.uspto import process_single_file

if __name__ == "__main__":
    with open("queue.txt", "r") as f:
        queue = f.readlines()

    with open("processed.txt", "r") as f:
        processed = f.readlines()

    for url in queue:
        if url.strip() in [ x.strip() for x in processed ]:
            print('Skipping ' + url )
        else:
            logging.error(f"Processing {url.strip()}")
            process_single_file(url.strip(), origin="remote")
            processed.append(url.strip())
            with open("processed.txt", "a") as f:
                f.write(url.strip() + "\n")
