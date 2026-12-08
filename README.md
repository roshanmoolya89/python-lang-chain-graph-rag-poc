# Gemini RAG Bot — Proof of Concept (POC)

> **POC / Experimental:** This project is a proof of concept created for experimentation,
> learning, and prototyping. It is not production-ready and APIs, behavior, configuration,
> and implementation details may change.

A command-line chatbot powered by Google's Gemini models, LangChain, and LangGraph.
The bot maintains conversation history for a single session and responds interactively
from the terminal.

## Features

- Interactive terminal chat
- Google Gemini model integration
- In-memory conversation state across messages
- Environment-based model and API configuration
- Simple exit commands

## Requirements

- Python 3.10 through 3.13 (Python 3.13 recommended)
- A Google AI API key
- macOS, Linux, or Windows

## Project Structure

```text
gemini-rag-bot/
├── chatbot.py       # Terminal chatbot and LangGraph workflow
├── requirements.txt # Python dependencies
├── .env             # Local API credentials and model configuration
└── .gitignore
```

## Setup

1. Clone the repository and enter the project directory:

   ```bash
   git clone <repository-url>
   cd gemini-rag-bot
   ```

2. Create and activate a virtual environment:

   **macOS/Linux**

   ```bash
   python3.13 -m venv .venv
   source .venv/bin/activate
   ```

   **Windows**

   ```bash
   py -3.13 -m venv .venv
   .venv\Scripts\activate
   ```

3. Install the dependencies:

   ```bash
   pip install -r requirements.txt
   ```

4. Create a `.env` file in the project root:

   ```dotenv
   GOOGLE_API_KEY=your_google_api_key
   LLM_MODEL=gemini-3.8-flash
   ```

   - `GOOGLE_API_KEY`: API key for Google AI.
   - `LLM_MODEL`: Gemini model identifier used by the application.

   Never commit `.env` or share your API key. The file is already excluded by
   `.gitignore`.

## Run the Chatbot

```bash
python chatbot.py
```

## Usage

Start the chatbot, then enter questions or prompts at the `You` prompt:

```text
You (q to exit | quit): Hello
Bot:  Hello! How can I help you today?
You (q to exit | quit): Briefly explain what LangGraph does.
Bot:  LangGraph is a framework for building stateful, controllable AI workflows as graphs.
You (q to exit | quit): quit
```

### Commands

| Input | Result |
| --- | --- |
| `q` | Exits the chatbot |
| `exit` | Exits the chatbot |
| `quit` | Exits the chatbot |
| Any other text | Sends the text as a user message to Gemini |

The bot uses the `session-1` thread and keeps conversation context in memory while
the process is running. Restarting `chatbot.py` starts a fresh conversation.

## How It Works

`chatbot.py` creates a LangGraph state graph with a single chatbot node. Each user
message is sent to `ChatGoogleGenerativeAI` together with the current conversation
state. `MemorySaver` stores the conversation in memory under the thread ID
`session-1`, so previous messages remain available until the process exits.

## Security

Keep API credentials outside source control and rotate them if they are exposed.
Conversation history is stored only in memory and is discarded when the application
stops.

## Troubleshooting

### Package has no matching distribution

If installation reports packages such as `onnxruntime` or `pulsar-client` are unavailable,
verify that you are using Python 3.10 through 3.13, with Python 3.13 recommended.
Some packages do not publish wheels for preview or very new Python versions.

Recreate the virtual environment explicitly:

```bash
deactivate 2>/dev/null || true
rm -rf .venv
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```
