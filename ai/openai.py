from openai import AzureOpenAI
import os
from typing import List 


client = AzureOpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    api_version= os.getenv("OPENAPI_API_VERION") , #"2023-12-01-preview",
    azure_endpoint=os.getenv("OPENAI_AZURE_ENDPOINT"),
)    



def get_embedding(query: str):
    response = client.embeddings.create(
        model="ada", input=query, encoding_format="float"
    )
    return response.data[0].embedding



def openai_response_with_history(
    messages: List[dict], response_mode=None, temperature=0, model = 'gpt35'
) -> str:
    """Get a response from OpenAI GPT4. The response can be in JSON or plain text.
    variables:
        query: str: The user query
        system_message: str: The system message to be passed to the model
        response_mode: str: The response mode. Can be "json" or "text"

    output:
        The response from OpenAI GPT4
    """
    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=temperature,
        response_format={"type": "json_object"} if response_mode == "json" else None,
    )

    return response.choices[0].message.content