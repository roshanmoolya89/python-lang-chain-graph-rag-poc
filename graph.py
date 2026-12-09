
import os
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.checkpoint.memory import MemorySaver
from langchain_core.messages import SystemMessage, trim_messages
from ingest import get_vectorstore


load_dotenv()
model = os.getenv("LLM_MODEL")
llm = ChatGoogleGenerativeAI(model=model)
vectorstore = get_vectorstore()
retriever = vectorstore.as_retriever(search_kwargs={"k":4})

class State(MessagesState):
    context : str
    question: str

def rewrite(state:State):
    messages = state["messages"]
    latest = str(messages[-1].text)

    if len(messages) == 1:
        return {"question" : latest}
    history = "\n".join(f"{m.type}: {m.text}" for m in messages[:-1][-6:])
    prompt = (
        "Rewrite the latest user message as a standalone question that makes "
        "sense without the conversation. Resolve words like 'it' or 'that'. "
        "If it is already standalone, return it unchanged. "
        "Return only the question.\n\n"
        f"Conversation:\n{history}\n\nLatest message: {latest}"
    )
    result = llm.invoke(prompt)
    print("REWRITTEN:", str(result.text)) 
    return {"question" : str(result.text)}

def retrieve(state: State):
    docs = retriever.invoke(state["question"])
    return {"context" : "\n\n".join(d.page_content for d in docs)}

def chatbot(state: State):
    system = SystemMessage(
        content="Answer using only the context below. "
        "if the anwser isn't in it, say you don't know.\n\n"
        f"Context:\n{state['context']}"
    )
    recent = trim_messages(
        state["messages"],
        strategy="last",
        max_tokens=10,
        token_counter=len,
        start_on="human",
    )
    reply = llm.invoke([system] + recent)
    return {"messages": [reply]}

builder = StateGraph(State)
builder.add_node("retrieve", retrieve)
builder.add_node("chatbot", chatbot)
builder.add_node("rewrite", rewrite)
builder.add_edge(START, "rewrite")
builder.add_edge("rewrite", "retrieve")
builder.add_edge("retrieve", "chatbot")
builder.add_edge("chatbot", END)

graph = builder.compile(checkpointer=MemorySaver())