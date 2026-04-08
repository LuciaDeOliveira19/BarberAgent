from app.llm.factory import build_llm
from app.tools.registry import get_tools

def build_dependencies():
    llm = build_llm()
    tools = get_tools()
    return {
        "llm": llm,
        "tools": tools,
    }
