import os
from dotenv import load_dotenv
import logging
import json 
logging.basicConfig(level=logging.ERROR)
load_dotenv()

from processing.uspto import load_and_extract_all_xmls_from_zip, parse_individual_xml_block, process_single_file, split_files

if __name__ == "__main__":

    url = 'https://bulkdata.uspto.gov/data/patent/grant/redbook/fulltext/2024/ipg240130.zip'
    processed =  load_and_extract_all_xmls_from_zip(url)
    xml_splits = split_files(processed)

    sample = xml_splits[1]
    res = parse_individual_xml_block(sample)    
    with open('sample.json', "w") as f:
        json.dump(res.model_dump(), f)
