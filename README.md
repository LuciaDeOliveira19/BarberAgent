# 💈 AI-Native Barber Scheduling Agent

This project implements an **AI-native scheduling system for a barber shop**, where the main interaction happens through a conversational agent capable of:

- understanding natural language
- extracting structured intent
- invoking tools to operate on the scheduling system
- maintaining session memory
- handling real-world constraints such as availability and conflicts

The goal is not to maximize the number of features, but to show a **clear AI-native architecture**, strong separation of concerns, robust tool usage, and a path for continuous improvement.

---

# 🚀 How to Run

## 1. Install dependencies

This project uses `uv` and defines dependencies in `pyproject.toml`.

```bash
uv sync
```

---

## 2. Configure environment variables

Create a `.env` file, or copy from `.env.example`.

Example:

```bash
DB_URL=sqlite:///./db.sqlite3
LANGSMITH_API_KEY=
GROQ_API_KEY=your_key_here
GROQ_MODEL=moonshotai/kimi-k2-instruct
```

---

## 3. Run the CLI

```bash
uv run python -m app.cli.main
```

---

## 4. Interact with the agent

Example prompts:

Reservame con Juan mañana a las 15  
¿Tenés algo hoy?  
El mismo peluquero que antes  
Pasalo a las 18  
¿Qué peluqueros hay disponibles mañana?

---

# 🧠 System Architecture

AI-native, tool-driven architecture:

- LangGraph agent orchestrates flow
- Tools encapsulate business logic
- SQLite is the source of truth
- Session memory enables context
- LLM used for interpretation only

---

# 🔄 Agent Flow

User → Interpret → Resolve → Validate → Route → Execute → Compose → Persist

---

# ⚙️ Design Decisions

- SQLite as source of truth
- Tools instead of direct DB access
- Hybrid AI + deterministic logic
- Explicit session memory

---

# 🧪 Running Tests

## Run all tests

```bash
uv run pytest
```

---

## Run specific test suites

### Unit tests

```bash
uv run pytest tests/unit
```

---

### Integration tests

```bash
uv run pytest tests/integration
```

---

### Behavior tests

```bash
uv run pytest tests/behavior
```

---

## Verbose mode

```bash
uv run pytest -v
```

---

## Run a single test file

```bash
uv run pytest tests/unit/test_tools.py
```

---

## Notes on testing

- Business logic is deterministic
- LLM is isolated to interpretation
- Tests do not depend on external providers
- Behavior tests validate natural language handling

---

# 🔍 Observability

LangSmith run:
https://smith.langchain.com/public/3a2cb6ee-1f9f-4aa3-9afd-ab35268a5232/r

---

# 🧠 Future Work

## Improve Agent

- better intent detection
- richer workflows

## Detect Failures

- monitor invalid calls
- track metrics

## Iterate Prompts & Tools

- version prompts
- expand tools

---

# 🎯 Summary

System focused on:

- robustness
- clarity
- evolvability
