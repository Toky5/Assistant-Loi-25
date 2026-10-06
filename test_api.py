import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI (
    api_key = os.getenv("GROQ_API_KEY"),
    base_url = "https://api.groq.com/openai/v1"
)

response = client.chat.completions.create(
model="openai/gpt-oss-20b",
    messages=[
        {"role": "user", "content": "Explique en une phrase ce qu'est un agent IA."}
    ]
)

print(response.choices[0].message.content)
print(response.model_dump_json(indent=2))