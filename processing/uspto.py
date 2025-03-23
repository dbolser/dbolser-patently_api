import os
from dotenv import load_dotenv
import concurrent.futures
import time

load_dotenv()
import logging
from ai.openai import get_embedding

import html
import re
from typing import List, Optional
from pydantic import BaseModel, Field
from bs4 import BeautifulSoup

from typing import List
from urllib.parse import urlparse


from azure.storage.blob import BlobServiceClient
import json

import requests
from io import BytesIO
from zipfile import ZipFile
from ai.keyphrase_extractors import extract_keywords_with_gpt
from vdb.postgresql import insert_or_replace_document_pg


CONNECTION_STRING = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
AZURE_BLOB_SERVICE_CLIENT = BlobServiceClient.from_connection_string(CONNECTION_STRING)
AZURE_BLOB_CONTAINER_NAME = os.getenv("AZURE_STORAGE_CONTAINER") #"usptodev" #"usptoprod"

ENABLE_EMBEDDING_GENERATION = False
ENABLE_KEYWORD_EXTRACTION = False
NUM_WORKERS = 20

class ReferentialDocument(BaseModel):
    publication_number: Optional[str] = None
    patent_office: Optional[str] = None
    application_number: Optional[str] = None
    reference: Optional[str] = None
    cited_by_examiner: bool
    document_type: str
    country: Optional[str] = None
    kind: Optional[str] = None
    metadata: Optional[dict] = {}


class Publication(BaseModel):
    publication_title: str
    publication_number: str
    publication_date: str
    grant_date: Optional[str] = None
    application_number: str
    application_type: str
    application_date: str
    application_status: str
    patent_office: str
    authors: List[str]
    organizations: List[str]
    attorneys: List[str] = Field(default_factory=list)
    attorney_organizations: List[str] = Field(default_factory=list)
    referential_documents: List[ReferentialDocument]
    sections: List[str]
    section_classes: List[str]
    section_class_subclasses: List[str]
    section_class_subclass_groups: List[str]
    abstract: List[str]
    descriptions: List[str]
    claims: List[str]


def parse_uspto_file(bs, keep_log: bool = False):
    """
    Parses a USPTO patent in a BeautifulSoup object.
    """

    patent_office = "uspto"
    grant_date = None
    publication_num = bs["file"].split("-")[0]
    application_status = "pending"
    if bs.name == ("us-patent-grant"):
        grant_date = bs.get("date-produced", None)
        application_status = "granted"

    publication_title = bs.find("invention-title").text
    publication_date = bs.find("publication-reference").find("date").text
    application_ref_bs = bs.find("application-reference")
    application_type = application_ref_bs["appl-type"]
    application_date = application_ref_bs.find("date").text
    application_number = application_ref_bs.find("doc-number").text

    referential_documents = []
    # {uspto_patents.publication_number,reference,cited_by_examiner,document_type,country,metadata (JSON)

    related_docs_bs = bs.find("us-related-documents")
    for related_doc_bs in (
        related_docs_bs.find_all(recursive=False) if related_docs_bs else []
    ):
        related_doc = {
            "publication_number": publication_num,
            "patent_office": patent_office,
            "application_number": application_number,
            "reference": None,
            "cited_by_examiner": None,
            "document_type": None,
            "country": None,
            "kind": None,
            "metadata": {},
        }
        if related_doc_bs.name in [
            "continuation",
            "division",
            "continuation-in-part",
            "reissue",
            "substitution",
            "us-reexamination-reissue-merger",
            "continuing-reissue",
        ]:
            document_type = related_doc_bs.name
            if document_type in [
                "us-reexamination-reissue-merger",
                "continuing-reissue",
            ]:
                document_type = "reissue"
            related_doc["document_type"] = document_type
            related_doc["cited_by_examiner"] = False
            for documents_bs in related_doc_bs.find_all(
                re.compile("(parent|child)-doc(ument)?$")
            ):
                for doc_bs in documents_bs.find_all("document-id"):
                    if doc_bs.parent.name == "parent-grant-document":
                        related_doc["reference"] = doc_bs.find("doc-number").text
                    elif doc_bs.parent.name == "parent-pct-document":
                        related_doc["metadata"]["parent_pct_number"] = doc_bs.find(
                            "doc-number"
                        ).text
                        related_doc["metadata"]["parent_pct_country"] = doc_bs.find(
                            "country"
                        ).text
                        related_doc["metadata"]["parent_pct_date"] = getattr(
                            doc_bs.find("date"), "text", None
                        )
                    elif doc_bs.parent.name == "parent-doc":
                        related_doc["country"] = doc_bs.find("country").text
                        related_doc["metadata"]["application_number"] = doc_bs.find(
                            "doc-number"
                        ).text
                        related_doc["metadata"]["application_date"] = getattr(
                            doc_bs.find("date"), "text", None
                        )
                    elif doc_bs.parent.name == "child-doc":
                        related_doc["metadata"]["child_application_number"] = (
                            doc_bs.find("doc-number").text
                        )
                        related_doc["metadata"]["parent_country"] = doc_bs.find(
                            "country"
                        ).text
        elif related_doc_bs.name in ["us-provisional-application"]:
            related_doc["document_type"] = "provisional"
            related_doc["cited_by_examiner"] = False
            related_doc["country"] = related_doc_bs.find("country").text
            related_doc["reference"] = related_doc_bs.find("doc-number").text
            related_doc["metadata"]["application_date"] = related_doc_bs.find(
                "date"
            ).text
        elif related_doc_bs.name in ["related-publication"]:
            related_doc["document_type"] = "prior"
            related_doc["cited_by_examiner"] = False
            related_doc["reference"] = related_doc_bs.find("doc-number").text
            related_doc["country"] = related_doc_bs.find("country").text
            related_doc["kind"] = related_doc_bs.find("kind").text
            related_doc["metadata"]["date"] = related_doc_bs.find("date").text
        else:
            raise KeyError(
                f"'{related_doc_bs.name}' is not setup to be included in referential documents."
            )
        referential_documents.append(related_doc)

    references = []
    refs_cited_bs = bs.find(re.compile(".*-references-cited"))
    if refs_cited_bs:
        for ref_bs in refs_cited_bs.find_all(re.compile(".*-citation")):
            doc_bs = ref_bs.find("document-id")
            if doc_bs:
                reference = {
                    "publication_number": publication_num,
                    "patent_office": patent_office,
                    "application_number": application_number,
                    "reference": doc_bs.find("doc-number").text,
                    "cited_by_examiner": "examiner" in ref_bs.find("category").text,
                    "document_type": "patent-reference",
                    "country": getattr(doc_bs.find("country"), "text", None),
                    "kind": getattr(doc_bs.find("kind"), "text", None),
                    "metadata": {
                        "name": getattr(doc_bs.find("name"), "text", None),
                        "date": getattr(doc_bs.find("date"), "text", None),
                    },
                }
            else:
                reference = {
                    "publication_number": publication_num,
                    "patent_office": patent_office,
                    "application_number": application_number,
                    "reference": ref_bs.find("othercit").text,
                    "cited_by_examiner": "examiner" in ref_bs.find("category").text,
                    "document_type": "other-reference",
                    "country": getattr(ref_bs.find("country"), "text", None),
                    "kind": None,
                    "metadata": {},
                }
            references.append(reference)
        referential_documents += references

    priority_claims = []
    priority_docs_bs = bs.find("priority-claims")
    if priority_docs_bs:
        for doc_bs in priority_docs_bs.find_all("priority-claim"):
            priority_claims.append(
                {
                    "publication_number": publication_num,
                    "patent_office": patent_office,
                    "application_number": application_number,
                    "reference": doc_bs.find("doc-number").text,
                    "cited_by_examiner": False,
                    "document_type": "other-reference",
                    "country": getattr(doc_bs.find("country"), "text", None),
                    "kind": None,
                    "metadata": {
                        "date": getattr(doc_bs.find("date"), "text", None),
                    },
                }
            )
        referential_documents += priority_claims

    # check to make sure all keys are proper -- TODO: this should be a test.
    for reference in referential_documents:
        expected_keys = {
            "publication_number",
            "patent_office",
            "application_number",
            "reference",
            "cited_by_examiner",
            "document_type",
            "country",
            "kind",
            "metadata",
        }
        missing_keys = expected_keys - set(reference.keys())
        bad_keys = set(reference.keys()) - expected_keys
        if missing_keys or bad_keys:
            raise KeyError(
                f"referential_documents has missing_keys: "
                f"{missing_keys} and bad_keys: {bad_keys} "
                f"for {reference}"
            )

    # International Patent Classification (IPC) Docs:
    # https://www.wipo.int/classifications/ipc/en/
    sections = {}
    section_classes = {}
    section_class_subclasses = {}
    section_class_subclass_groups = {}
    for classes in bs.find_all("classifications-ipcr"):
        for el in classes.find_all("classification-ipcr"):

            section = el.find("section").text

            classification = section
            classification += el.find("class").text
            classification += el.find("subclass").text

            group = el.find("main-group").text + "/"
            group += el.find("subgroup").text

            sections[section] = True
            section_classes[section + el.find("class").text] = True
            section_class_subclasses[classification] = True
            section_class_subclass_groups[classification + " " + group] = True

    if not sections:
        re_classification = re.compile(
            r"(?P<section>[A-Z])"
            + r"(?P<class>[0-9]{2})"
            + r"(?P<subclass>[A-Z])"
            + r"\s?(?P<maingroup>[0-9]{1,4})"
            + r"\s?/\s?"
            + r"(?P<subgroup>[0-9]{2,6})"
        )
        re_classification_tag = re.compile(
            "(classification-ipc(r)?)|(classification-cpc(-text)?)"
        )
        for classes in bs.find_all(
            re.compile("us-bibliographic-data-(grant|application)")
        ):
            for el in classes.find_all(re_classification_tag):
                if "citation" in el.parent.name:
                    continue  # skip anything that's not the patent itself
                classification = getattr(
                    el.find("main-classification"), "text", el.text
                )
                re_value = re_classification.match(classification)
                if re_value is not None:
                    section = re_value.group("section")
                    section_class = section + re_value.group("class")
                    section_subclass = section_class + re_value.group("subclass")

                    group = (
                        re_value.group("maingroup") + "/" + re_value.group("subgroup")
                    )

                    sections[section] = True
                    section_classes[section_class] = True
                    section_class_subclasses[section_subclass] = True
                    section_class_subclass_groups[section_subclass + " " + group] = True

    def build_name(bs_el):
        """Creates a name '<First> <Last>'"""
        # [First Name, Last Name]
        name_builder = []
        for attr_name in ["first-name", "last-name"]:
            value = getattr(bs_el.find(attr_name), "text", "")
            if value and value != "unknown":
                name_builder.append(value)
        name = ""
        if name_builder:
            name = " ".join(name_builder).strip()
        return name

    def build_org(bs_el):
        """Creates an organization '<org>, <city>, <country>'"""
        # org_builder: [organization, city, country]
        org_builder = []
        for attr_name in ["orgname", "city", "country"]:
            value = getattr(bs_el.find(attr_name), "text", "")
            if value and value != "unknown":
                org_builder.append(value)
        org_name = ""
        if org_builder:
            org_name = ", ".join(org_builder).strip()
        return org_name

    authors = []
    organizations = []
    attorneys = []
    attorney_organizations = []
    for parties in bs.find_all(re.compile("^.*parties")):
        for inventors in parties.find_all(re.compile("inventors|applicants")):
            for el in inventors.find_all("addressbook"):
                # inventor_name: " ".join([first, last])
                inventor_name = build_name(el)
                if inventor_name:
                    authors.append(inventor_name)

        for applicants in parties.find_all(re.compile("^.*applicants")):
            for el in applicants.find_all("addressbook"):
                # org_name: ", ".join([organization, city, country])
                org_name = build_org(el)
                if org_name:
                    organizations.append(org_name)

        for agents in parties.find_all(re.compile("^.*agents")):
            for agent in agents.find_all("agent", attrs={"rep-type": "attorney"}):
                for el in agent.find_all("addressbook"):
                    # attorney_name: " ".join([first, last])
                    attorney_name = build_name(el)
                    if attorney_name:
                        attorneys.append(attorney_name)

                    # org_name: ", ".join([organization, city, country])
                    org_name = build_org(el)
                    if org_name:
                        attorney_organizations.append(org_name)

    abstracts = []
    for el in bs.find_all("abstract"):
        abstracts.append(el.text.strip("\n"))

    descriptions = []
    for el in bs.find_all("description"):
        descriptions.append(el.text.strip("\n"))

    claims = []
    for el in bs.find_all("claim"):
        claims.append(el.text.strip("\n"))

    uspto_patent = {
        "publication_title": publication_title,
        "publication_number": publication_num,
        "publication_date": publication_date,
        "grant_date": grant_date,
        "application_number": application_number,
        "application_type": application_type,
        "application_date": application_date,
        "application_status": application_status,
        "patent_office": patent_office,
        "authors": authors,  # list
        "organizations": organizations,  # list
        "attorneys": attorneys,  # list
        "attorney_organizations": attorney_organizations,  # list
        "referential_documents": referential_documents,
        "sections": list(sections.keys()),
        "section_classes": list(section_classes.keys()),
        "section_class_subclasses": list(section_class_subclasses.keys()),
        "section_class_subclass_groups": list(section_class_subclass_groups.keys()),
        "abstract": abstracts,  # list
        "descriptions": descriptions,  # list
        "claims": claims,  # list
    }

    return uspto_patent


def parse_individual_xml_block(xml_block: str):
    bs = BeautifulSoup(xml_block, "lxml")
    application = bs.find("us-patent-application")
    if application is None:
        logging.info("Not an application, should be a grant.")
        application = bs.find("us-patent-grant")
        if application is None:
            if bs.find("sequence-cwu") is not None:
                return None
            raise ValueError("No patent application or grant found in file")
    else:
        logging.info("Found application")

    r = parse_uspto_file(application)

    return Publication(**r)


def embedding_text_extractor(input_data: dict, keys_to_embed: List[str]):
    """Extracts text from a dictionary and returns the text to embed."""
    text = ""
    for key in keys_to_embed:
        data = input_data[key]
        if type(data) == list:
            ntext = "\n".join(data)
        elif type(data) == str:
            ntext = data
        else:
            ntext = str(data)
        text += key + ": " + ntext + " \n\n"
    return text


def get_storage_object(
    element: Publication,
    keys_to_embed=["abstract", "publication_title"],  # , "application_type", "claims"],
    keys_to_drop=[],
    extract_keywords = ENABLE_KEYWORD_EXTRACTION,  # done in future by enginuity-cronjob
    generate_embedding = ENABLE_EMBEDDING_GENERATION, # done by enginuiy-cronjob
):
    """Inserts a patent into the collection."""
    json_object = element.model_dump()
    if generate_embedding:
        text = embedding_text_extractor(json_object, keys_to_embed)
        vector = get_embedding(text)
    # drop keys
    for key in keys_to_drop:
        json_object.pop(key, None)

    if extract_keywords:
        abstract = json_object.get("abstract", [])
        if len(abstract) and len(abstract[0]):
            json_object["keywords"] = extract_keywords_with_gpt(abstract[0])
        else:
            json_object["keywords"] = []    
    #logging.error(f"Document {element.application_number}, length: {len(abstract[0])}, keywords: {json_object["keywords"]}")
    
    metadata = fixDict(json_object)
    metadata.pop("referential_documents")

    if generate_embedding:
        data = [
            {
                "_id": element.application_number,
                "path": f"{element.application_number}/{element.publication_number}",
                "values": vector,
                "metadata": metadata,
            }
        ]
    else:
        data = [
            {
                "_id": element.application_number,
                "path": f"{element.application_number}/{element.publication_number}",
                "values": None,
                "metadata": metadata,
            }
        ]

    # res = myIndex.upsert(vectors=data)
    return data


def load_and_extract_all_xmls_from_zip(url):
    logging.info(f"Fetching {url}")
    # Send a GET request to the URL to fetch the ZIP file
    response = requests.get(url)
    # Make sure the request was successful
    response.raise_for_status()

    # Use BytesIO to create an in-memory file
    zip_in_memory = BytesIO(response.content)

    xml_contents = []  # List to hold the contents of all XML files

    # Use zipfile to open the zip file stored in memory
    with ZipFile(zip_in_memory, "r") as zip_ref:
        # Iterate through each item in the ZIP file
        for file_info in zip_ref.infolist():
            if file_info.filename.endswith(".xml"):
                logging.info("Extracting " + file_info.filename)
                # Extract the XML file content
                with zip_ref.open(file_info.filename) as xml_file:
                    xml_content = xml_file.read()
                    # Add the decoded content of the XML to the list
                    xml_contents.append(xml_content.decode("utf-8"))

    # Return the list of XML file contents
    return xml_contents


def split_files(xml_texts):
    all_xml_splits = []
    for xml_text in xml_texts:
        xml_splits = xml_text.split('<?xml version="1.0" encoding="UTF-8"?>')
        if len(xml_splits) and not xml_splits[0]:
            xml_splits = xml_splits[1:]

        all_xml_splits += xml_splits
    logging.info(f"Found {len(all_xml_splits)} submissions")
    return all_xml_splits


def load_filename(filename):
    with open(filename, "r") as fp:
        xml_text = html.unescape(fp.read())

    return xml_text


def fixDict(t):
    if isinstance(t, dict):
        return {k: fixDict(v) for k, v in t.items()}
    elif isinstance(t, list):
        return [fixDict(v) for v in t]
    if t is None:
        return "None"
    elif isinstance(t, str):
        return t
    elif isinstance(t, int):
        return t
    return t


def list_folders_in_blob(
    client: BlobServiceClient = AZURE_BLOB_SERVICE_CLIENT,
    container_name: str = AZURE_BLOB_CONTAINER_NAME,
) -> list:
    """List all folders in a blob container"""
    container_client = client.get_container_client(container_name)
    folders = set()

    return client, container_name, container_client
    for blob in container_client.list_blobs():
        # Split the blob name by '/' to simulate a folder structure
        parts = blob.name.split("/")
        if len(parts) > 1:
            # Add the folder part to the set if it's not just a file in the root
            folder = parts[0]
            folders.add(folder)

    return list(folders)


# Example usage:
# AZURE_BLOB_SERVICE_CLIENT = BlobServiceClient.from_connection_string("your_connection_string_here")
# container_name = "your_container_name_here"
# folders = list_folders_in_blob(AZURE_BLOB_SERVICE_CLIENT, container_name)
# print(folders)


def save_json_remote(
    file_name: str,
    data: dict,
    client: BlobServiceClient = AZURE_BLOB_SERVICE_CLIENT,
    container_name: str = AZURE_BLOB_CONTAINER_NAME,
    overwrite: bool = True,
) -> None:
    """Save a json file to a remote container"""
    container_client = client.get_container_client(container_name)
    blob_client = container_client.get_blob_client(file_name)
    blob_client.upload_blob(json.dumps(data), overwrite=overwrite)

def process_single_patent(xml_split, upload_to_vdb):
    """Processes a single patent XML block."""
    try:
        res = parse_individual_xml_block(xml_split)
        if res is None:
            # logging.error("process_single_patent: Failed to process a patent (parse_individual_xml_block returned None)")
            # logging.error(xml_split) usualy these are dtd blocks which we are ignoring atm.
            return None

        logging.info(f"Processing {res.application_number}/{res.publication_number}")
        storage_object = get_storage_object(res)
        save_json_remote(
            f"{res.application_number}/{res.publication_number}", storage_object
        )
        if upload_to_vdb:
            document_data = storage_object[0]
            is_pending = document_data["metadata"]["application_status"] == "pending"
            insert_or_replace_document_pg(document_data, is_pending)

        return res.application_number  # return success indicator

    except Exception as e:
        logging.error(f"process_single_patent: Failed to process a patent")
        if res and hasattr(res, "application_number"):
            logging.error(f"process_single_patent failing application_number: {res.application_number}")
        logging.error(f"Exception type: {type(e).__name__}")
        logging.error(f"Exception message: {str(e)}")
        # logging.error(f"xml_split causing the error:\n {xml_split}") #additionally log xml-content
        return None

def process_single_file(filename, origin="remote", upload_to_vdb=True, max_workers=NUM_WORKERS):
    """
    Processes a ZIP file or a single XML file, handling multiple patents in parallel.

    Args:
        filename (str): The URL to the ZIP file or the path to the local XML file.
        origin (str, optional): "remote" for ZIP files from a URL, "local" for a local XML file. Defaults to "remote".
        upload_to_vdb (bool, optional): Whether to upload data to the vector database. Defaults to True.
        max_workers (int, optional): The maximum number of worker threads for parallel processing. Defaults to 4.
    """
    if origin == "remote":
        xml_texts = load_and_extract_all_xmls_from_zip(filename)
        xml_splits = split_files(xml_texts)
    else:
        xml_text = load_filename(filename)
        xml_splits = split_files([xml_text])

    parsed_url = urlparse(filename)
    fname = os.path.basename(parsed_url.path)
    start_time =  time.time() 
    logging.error(
        f"Starting parallel processing of {len(xml_splits)} patent submissions from '{fname}' "
        f"at {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(start_time))}"
    )
    failed = []
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Process each XML block in parallel
        futures = [executor.submit(process_single_patent, xml_split, upload_to_vdb) for xml_split in xml_splits]

        for n, future in enumerate(concurrent.futures.as_completed(futures)):
            batch_start_time = time.time()
            if n % 2000 == 0 and n > 0:
                batch_duration = time.time() - batch_start_time
                if batch_duration == 0:
                    batch_duration = 0.0001
                patents_per_second = n / batch_duration
                logging.error(
                    f"Processing {n}/{len(xml_splits)} ({int(100 * n / len(xml_splits))}%) "
                    f"from {fname} — batch duration: {batch_duration:.2f}s, speed: {patents_per_second:.2f} patents/sec"
                )    
            try:
                application_number = future.result()
                if application_number is None:
                    logging.info(f"process_single_file: Failed to process one patent submission")
            except Exception as e:
                 logging.error(f"process_single_file: exception processing a patent")
                 logging.error(e)
                 failed.append(e)
                 
    duration = time.time() - start_time
    if duration == 0:
        duration = 0.0001
    patents_per_second = len(xml_splits) / duration
    logging.error(
        f"Finished processing {len(xml_splits)} patent submissions from '{fname}' "
        f"in {duration:.2f}s — speed: {patents_per_second:.2f} patents/sec"
    )    
    if len(failed) > 0:
        logging.error(f"Failed to process {len(failed)} submissions")
    return len(xml_splits), len(failed)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)  # Set the desired logging level
    process_single_file(
        "https://bulkdata.uspto.gov/data/patent/application/redbook/fulltext/2024/ipa240125.zip",
        origin="remote",
    )
