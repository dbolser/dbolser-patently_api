from openai import AzureOpenAI
import os

client = AzureOpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    api_version="2023-12-01-preview",
    azure_endpoint=os.getenv("OPENAI_AZURE_ENDPOINT"),
)


def get_embedding(query: str):
    response = client.embeddings.create(
        model="adaembedding", input=query, encoding_format="float"
    )
    return response.data[0].embedding
