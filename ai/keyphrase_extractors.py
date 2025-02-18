
import os
import json
import time
from ai.openai import openai_response_with_history
import logging


system_message = '''Your job is to come up with key tags that describe the patent abstract below. 
Generate a maximum of 15 tags that you think best describe the product pitched below. These should describe all technologies, techniques or methodologies mentioned.   
These can be single words or short phrases. Return a JSON with the following format:
{"tags": [ ... ]}
'''

def extract_keywords_with_gpt( input_string ):
    history =  [ {
        'role': 'assistant',
        'content': system_message,
        }, 
        {
        'role': 'user', 
        "content": input_string + '\n\n ASSISTANT: \n{ "tags": ['  }
        ]
    try:
        response = openai_response_with_history( history, temperature = 0, model = os.getenv("OPENAPI_MODEL"))
    except Exception as e:
        if '429' in str(e):
            logging.error(f"openai_response_with_history error - throtteling...: {e}")
            time.sleep(60)
            # print('/', end = "")
            response = openai_response_with_history( history, temperature = 0, model = os.getenv("OPENAPI_MODEL"))
        else:
            logging.error(f"openai_response_with_history error: {e}")
            return ""

    try:
        tags = json.loads( '{"tags": [' + response )['tags']
    except:
        tags = response 
    
    # print('*', end = "")
    return tags 