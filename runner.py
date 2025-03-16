from dotenv import load_dotenv
from concurrent.futures import ThreadPoolExecutor
import logging
import threading
import time
import os
lock = threading.Lock() 

logging.basicConfig(level=logging.ERROR)
load_dotenv()
azure_connection_string = os.getenv("AZURE_STORAGE_CONNECTION_STRING")

from processing.uspto import process_single_file


def process_url(url):
    start_time = time.time()  # Start timer
    url = url.strip()
    worker_id = os.getpid()  # Get worker ID (useful for debugging)
    
    with lock:
        with open("processed.txt", "r") as f:
            processed = {x.strip() for x in f.readlines()}
        
        with open("started.txt", "r") as f:
            started = {x.strip() for x in f.readlines()}

    if url in processed:
        logging.info(f"Worker {worker_id}: Skipping {url} (already processed)")
        return

    if url in started:
        logging.info(f"Worker {worker_id}: Skipping {url} (already started)")
        return

    logging.error(f"Worker {worker_id}: Processing {url}")

    with lock:
        with open("started.txt", "a") as f:
            f.write(url + "\n")

    process_single_file(url, origin="remote")  # Your existing function

    elapsed_time = time.time() - start_time  # Compute execution time

    with lock:
        with open("processed.txt", "a") as f:
            f.write(url + "\n")

    logging.info(f"Worker {worker_id}: Finished {url} in {elapsed_time:.2f}s")

if __name__ == "__main__":
    with open("grants.txt", "r") as f:
        queue = {x.strip() for x in f.readlines()}

    with open("processed.txt", "r") as f:
        processed = {x.strip() for x in f.readlines()}

    to_process = queue - processed  # Skip already processed

    with ThreadPoolExecutor(max_workers=10) as executor:
        executor.map(process_url, to_process)
