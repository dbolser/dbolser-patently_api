import unittest
import os
import json
from unittest.mock import patch, MagicMock
from io import BytesIO
from zipfile import ZipFile

from processing.uspto import (
    process_single_file,
    process_single_patent,
    parse_individual_xml_block,
    get_storage_object,
    Publication
)
import logging

# Configure logging for the tests
logging.basicConfig(level=logging.ERROR)  # Set the desired logging level for tests

class TestUSPTOProcessing(unittest.TestCase):

    @patch('requests.get')
    @patch('processing.uspto.save_json_remote')
    @patch('processing.uspto.insert_or_replace_document_pg')
    def test_process_single_file_remote(self, mock_insert, mock_save_json, mock_get):
        """
        Test the process_single_file function with a mocked remote ZIP file.
        """
        # Create a mock ZIP file in memory
        zip_buffer = BytesIO()
        with ZipFile(zip_buffer, 'w') as zf:
            zf.writestr('patent_1.xml', '<?xml version="1.0" encoding="UTF-8"?><us-patent-application file="12345-file"><invention-title>Test Patent</invention-title><publication-reference><date>20231026</date></publication-reference><application-reference appl-type="utility"><doc-number>12345</doc-number><date>20221026</date></application-reference><us-related-documents></us-related-documents><abstract>abstract</abstract><description>description</description><claim>claim</claim></us-patent-application>')
            zf.writestr('patent_2.xml', '<?xml version="1.0" encoding="UTF-8"?><us-patent-grant file="54321-file" date-produced="20240101"><invention-title>Test Grant</invention-title><publication-reference><date>20240101</date></publication-reference><application-reference appl-type="utility"><doc-number>54321</doc-number><date>20230101</date></application-reference><us-related-documents></us-related-documents><abstract>abstract</abstract><description>description</description><claim>claim</claim></us-patent-grant>')
        zip_buffer.seek(0)

        # Mock the response from requests.get
        mock_response = MagicMock()
        mock_response.content = zip_buffer.read()
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response

        # Call the function
        process_single_file('http://example.com/test.zip', origin='remote', upload_to_vdb=True, max_workers=1)
        
        # Assertions
        self.assertEqual(mock_get.call_count, 1)
        self.assertEqual(mock_save_json.call_count, 2)
        self.assertEqual(mock_insert.call_count, 2)

        #check if storage objects have been saved correctly
        call_args = [x.args[1][0] for x in mock_save_json.call_args_list]
        self.assertEqual(len(call_args), 2)

        #checking the first storage object
        first_storage_object = call_args[0]
        self.assertTrue("metadata" in first_storage_object)
        self.assertTrue("_id" in first_storage_object)
        # self.assertTrue("values" in first_storage_object)
        self.assertTrue(first_storage_object["_id"] == "12345")
        self.assertTrue("application_status" in first_storage_object["metadata"])
        self.assertTrue(first_storage_object["metadata"]["application_status"] == "pending")
        # self.assertTrue("keywords" in first_storage_object["metadata"])

        #checking the second storage object
        second_storage_object = call_args[1]
        self.assertTrue("metadata" in second_storage_object)
        self.assertTrue("_id" in second_storage_object)
        # self.assertTrue("values" in second_storage_object)
        self.assertTrue(second_storage_object["_id"] == "54321")
        self.assertTrue("application_status" in second_storage_object["metadata"])
        self.assertTrue(second_storage_object["metadata"]["application_status"] == "granted")
        # self.assertTrue("keywords" in second_storage_object["metadata"])

        # Check if the insert_or_replace_document_pg function was called with proper parameters
        mock_insert.assert_called()
        
        call_args = [x.args for x in mock_insert.call_args_list]

        self.assertTrue(call_args[0][0]["_id"] == "12345")
        self.assertTrue(call_args[0][1] == True)
        self.assertTrue(call_args[1][0]["_id"] == "54321")
        self.assertTrue(call_args[1][1] == False)

    @patch('processing.uspto.save_json_remote')
    @patch('processing.uspto.insert_or_replace_document_pg')
    def test_process_single_file_local(self, mock_insert, mock_save_json):
        """
        Test process_single_file function with a local XML file.
        """
        # Create a dummy XML file
        xml_content = '<?xml version="1.0" encoding="UTF-8"?><us-patent-application file="12345-file"><invention-title>Test Patent</invention-title><publication-reference><date>20231026</date></publication-reference><application-reference appl-type="utility"><doc-number>12345</doc-number><date>20221026</date></application-reference><us-related-documents></us-related-documents><abstract>abstract</abstract><description>description</description><claim>claim</claim></us-patent-application>'
        with open('test.xml', 'w') as f:
            f.write(xml_content)

        # Call the function
        process_single_file('test.xml', origin='local', upload_to_vdb=True, max_workers=1)

        # Assertions
        self.assertEqual(mock_save_json.call_count, 1)
        self.assertEqual(mock_insert.call_count, 1)
        
        #cleanup file
        os.remove("test.xml")

        #checking the storage object
        first_storage_object = mock_save_json.call_args_list[0].args[1][0]
        self.assertTrue("metadata" in first_storage_object)
        self.assertTrue("_id" in first_storage_object)
        # self.assertTrue("values" in first_storage_object)
        self.assertTrue(first_storage_object["_id"] == "12345")
        self.assertTrue("application_status" in first_storage_object["metadata"])
        self.assertTrue(first_storage_object["metadata"]["application_status"] == "pending")
        # self.assertTrue("keywords" in first_storage_object["metadata"])
    
        # Check if the insert_or_replace_document_pg function was called with proper parameters
        mock_insert.assert_called()
        call_args = mock_insert.call_args.args
        self.assertTrue(call_args[0]["_id"] == "12345")
        self.assertTrue(call_args[1] == True)


    @patch('processing.uspto.get_storage_object')
    @patch('processing.uspto.save_json_remote')
    @patch('processing.uspto.insert_or_replace_document_pg')
    def test_process_single_patent(self, mock_insert, mock_save_json, mock_get_storage):
        """
        Test process_single_patent function.
        """
        # Mock the get_storage_object return value
        mock_storage_object = [{"_id": "12345", "path":"12345/12345", "values":[0.1,0.2], "metadata": {"application_status":"pending"}}]
        mock_get_storage.return_value = mock_storage_object

        # Mocking the Publication return value of parse_individual_xml_block
        with patch("processing.uspto.parse_individual_xml_block") as mock_parse:
            # Create a mock Publication object
            mock_publication = MagicMock(spec=Publication)
            mock_publication.application_number = "12345"
            mock_publication.publication_number = "12345"

            # Set the mock return value
            mock_parse.return_value = mock_publication
            
            xml_content = '<?xml version="1.0" encoding="UTF-8"?><us-patent-application file="12345-file"><invention-title>Test Patent</invention-title><publication-reference><date>20231026</date></publication-reference><application-reference appl-type="utility"><doc-number>12345</doc-number><date>20221026</date></application-reference><us-related-documents></us-related-documents><abstract>abstract</abstract><description>description</description><claim>claim</claim></us-patent-application>'

            # Call the function
            result = process_single_patent(xml_content, upload_to_vdb=True)

            # Assertions
            self.assertEqual(result, "12345")
            mock_get_storage.assert_called_once()
            mock_save_json.assert_called_once()
            mock_insert.assert_called_once()

            # Check if the insert_or_replace_document_pg function was called with proper parameters
            mock_insert.assert_called()
            call_args = mock_insert.call_args.args
            self.assertTrue(call_args[0]["_id"] == "12345")
            self.assertTrue(call_args[1] == True)

    @patch('processing.uspto.get_embedding')
    @patch('processing.uspto.extract_keywords_with_gpt')
    def test_get_storage_object(self, mock_keywords, mock_get_embedding):
        """Test get_storage_object function."""
        # Define a sample Publication object
        publication = Publication(
            publication_title="Test Title",
            publication_number="12345",
            publication_date="20230101",
            application_number="12345",
            application_type="utility",
            application_date="20220101",
            application_status="pending",
            patent_office="uspto",
            authors=["Author 1"],
            organizations=["Org 1"],
            referential_documents=[],
            sections=["A"],
            section_classes=["A01"],
            section_class_subclasses=["A01B"],
            section_class_subclass_groups=["A01B 1/00"],
            abstract=["This is an abstract."],
            descriptions=["This is a description."],
            claims=["This is a claim."]
        )

        # Mock the get_embedding return value
        mock_get_embedding.return_value = [0.1, 0.2, 0.3]

        # Mock the keyword extraction return value
        mock_keywords.return_value = ["keyword1", "keyword2"]

        # Call the function
        storage_object_list = get_storage_object(publication)

        # Assertions
        self.assertEqual(len(storage_object_list), 1)
        storage_object = storage_object_list[0]
        self.assertEqual(storage_object["_id"], "12345")
        self.assertEqual(storage_object["path"], "12345/12345")
        # self.assertEqual(storage_object["values"], [0.1, 0.2, 0.3])
        self.assertTrue("metadata" in storage_object)
        self.assertTrue("application_status" in storage_object["metadata"])
        self.assertTrue(storage_object["metadata"]["application_status"] == "pending")
        # self.assertTrue("keywords" in storage_object["metadata"])
        # self.assertTrue(storage_object["metadata"]["keywords"] == ["keyword1", "keyword2"])
        
        
        #checking if embedding_text_extractor was called as expected
        # mock_get_embedding.assert_called()
        # embedding_args = mock_get_embedding.call_args_list[0].args[0]
        # self.assertTrue("abstract: This is an abstract." in embedding_args)
        # self.assertTrue("publication_title: Test Title" in embedding_args)

        #checking if keywords are called as expected
        # mock_keywords.assert_called()
        # keyword_args = mock_keywords.call_args_list[0].args[0]
        # self.assertTrue("This is an abstract." == keyword_args)

    def test_parse_individual_xml_block_appliction(self):
        """
        Test parse_individual_xml_block function with application.
        """
        xml_content = '<?xml version="1.0" encoding="UTF-8"?><us-patent-application file="12345-file"><invention-title>Test Patent</invention-title><publication-reference><date>20231026</date></publication-reference><application-reference appl-type="utility"><doc-number>12345</doc-number><date>20221026</date></application-reference><us-related-documents></us-related-documents><abstract>abstract</abstract><description>description</description><claim>claim</claim></us-patent-application>'
        result = parse_individual_xml_block(xml_content)
        self.assertEqual(result.application_number, "12345")
        self.assertEqual(result.application_status, "pending")
        self.assertEqual(result.publication_title, "Test Patent")

    def test_parse_individual_xml_block_grant(self):
        """
        Test parse_individual_xml_block function with a patent grant.
        """
        xml_content = '<?xml version="1.0" encoding="UTF-8"?><us-patent-grant file="54321-file" date-produced="20240101"><invention-title>Test Grant</invention-title><publication-reference><date>20240101</date></publication-reference><application-reference appl-type="utility"><doc-number>54321</doc-number><date>20230101</date></application-reference><us-related-documents></us-related-documents><abstract>abstract</abstract><description>description</description><claim>claim</claim></us-patent-grant>'
        result = parse_individual_xml_block(xml_content)
        self.assertEqual(result.application_number, "54321")
        self.assertEqual(result.application_status, "granted")
        self.assertEqual(result.publication_title, "Test Grant")
        self.assertEqual(result.grant_date, "20240101")
    
    def test_parse_individual_xml_block_none(self):
        """
        Test parse_individual_xml_block function if content is not valid.
        """
        xml_content = '<?xml version="1.0" encoding="UTF-8"?><sequence-cwu></sequence-cwu>'
        result = parse_individual_xml_block(xml_content)
        self.assertEqual(result, None)        

    def test_parse_individual_xml_block_error(self):
        """
        Test parse_individual_xml_block function if content is neither a patent nor an application.
        """
        xml_content = '<?xml version="1.0" encoding="UTF-8"?><wrong></wrong>'
        with self.assertRaises(ValueError):
            parse_individual_xml_block(xml_content)



if __name__ == '__main__':
    unittest.main()

