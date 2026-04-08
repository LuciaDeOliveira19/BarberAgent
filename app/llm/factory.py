import os
from langchain_groq import ChatGroq

from dotenv import load_dotenv

load_dotenv()

def build_llm():
    return ChatGroq(
        model=os.getenv("GROQ_MODEL", "moonshotai/kimi-k2-instruct"),
        api_key=os.getenv("GROQ_API_KEY"),
        temperature=0,
    )
