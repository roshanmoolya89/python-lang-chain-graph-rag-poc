from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from graph import graph

app = FastAPI()

class ChatRequest(BaseModel):
    message: str
    session_id: str = "default"

@app.post("/chat")
def chat(req: ChatRequest):
    config = {"configurable": {"thread_id": req.session_id}}
    result = graph.invoke({"messages": [("user", req.message)]}, config)
    return { "reply": str(result["messages"][-1].text)}

app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")