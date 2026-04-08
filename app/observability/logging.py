"""
Structured logging and LangSmith integration hooks.
"""
import logging
import json

import os
from typing import Any, Dict, Optional


# Activar LangSmith tracing por entorno
os.environ["LANGSMITH_TRACING"] = "true"
try:
	from langsmith import traceable
	LANGSMITH_AVAILABLE = True
except ImportError:
	LANGSMITH_AVAILABLE = False

logger = logging.getLogger("salon_ai_scheduler")
handler = logging.FileHandler("agent.log", encoding="utf-8")
formatter = logging.Formatter('%(message)s')
handler.setFormatter(formatter)
logger.addHandler(handler)
logger.setLevel(logging.INFO)

def log_structured(data: Dict[str, Any], level: str = "info"):
	msg = json.dumps(data, ensure_ascii=False, default=str)
	if level == "info":
		logger.info(msg)
	elif level == "error":
		logger.error(msg)
	else:
		logger.debug(msg)

def log_error(error: str, context: Optional[Dict[str, Any]] = None):
	data = {"error": error}
	if context:
		data.update(context)
	log_structured(data, level="error")


# Decorator to instrument functions with LangSmith
def trace_langsmith(func):
	if LANGSMITH_AVAILABLE:
		return traceable(func)
	return func