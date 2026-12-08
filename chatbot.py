import os
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.checkpoint.memory import MemorySaver

load_dotenv()
model = os.getenv("LLM_MODEL")
llm = ChatGoogleGenerativeAI(model=model)

def chatbot(state: MessagesState):
    return {"messages": [llm.invoke(state["messages"])]}

builder = StateGraph(MessagesState)
builder.add_node("chatbot", chatbot)
builder.add_edge(START, "chatbot")
builder.add_edge("chatbot", END)

graph = builder.compile(checkpointer=MemorySaver())

config = {"configurable" : {"thread_id" : "session-1"}}

while True:
    user_input = input("You (q to exit | quit): ")
    if user_input.lower() in ("q", "exit", "quit"):
        break
    result = graph.invoke({"messages" : [("user", user_input)]}, config)
    print("Bot: ", result["messages"][-1].text)
