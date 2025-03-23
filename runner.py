from dotenv import load_dotenv
from concurrent.futures import ThreadPoolExecutor
import logging
import threading
import time
import os
from urllib.parse import urlparse

lock = threading.Lock()

logging.basicConfig(level=logging.ERROR)
load_dotenv()
azure_connection_string = os.getenv("AZURE_STORAGE_CONNECTION_STRING")

from processing.uspto import process_single_file

def read_file_lines(filename):
    """Safely read lines from a file with a lock."""
    with lock:
        with open(filename, "r") as f:
            return {x.strip() for x in f.readlines()}

def append_to_file(filename, content):
    """Safely append a line to a file with a lock."""
    with lock:
        with open(filename, "a", buffering=1) as f:
            f.write(content + "\n")

def process_url(url):
    start_time = time.time()
    worker_id = threading.get_ident()

    if url in read_file_lines("processed.txt"):
        logging.info(f"Worker {worker_id}: Skipping {url} (already processed)")
        return

    if url in read_file_lines("started.txt"):
        logging.info(f"Worker {worker_id}: Skipping {url} (already started)")
        return

    append_to_file("started.txt", url)
    try:
        parsed_url = urlparse(url)  
        fname = os.path.basename(parsed_url.path)
        logging.error(
            f"Worker {worker_id}: Start processing {fname} "
            f"at {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(start_time))}"
        )
        total_patents, failed =process_single_file(url, origin="remote")
    except Exception as e:
        logging.error(f"Worker {worker_id}: Error processing {url}: {e}")
        return

    elapsed_time = time.time() - start_time
    if elapsed_time == 0:
        elapsed_time = 0.01
    patents_per_second = total_patents / elapsed_time
    append_to_file("processed.txt", url)

    logging.error(f"Worker {worker_id}: Finished {fname} in {elapsed_time:.2f}s, {total_patents} patents, {failed} failed, speed: {patents_per_second:.2f} patents/s")

if __name__ == "__main__":
    queue = read_file_lines("grants.txt")
    processed = read_file_lines("processed.txt")

    to_process = queue - processed

    with ThreadPoolExecutor(max_workers=20) as executor:
        executor.map(process_url, to_process)
