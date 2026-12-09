import logging
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from graph import graph

app = FastAPI()
logger = logging.getLogger("chat")

class ChatRequest(BaseModel):
    message: str
    session_id: str = "default"

@app.post("/chat")
def chat(req: ChatRequest):
    config = {"configurable": {"thread_id": req.session_id}}
    try:
        result = graph.invoke({"messages": [("user", req.message)]}, config)
    except Exception:
        logger.exception("graph failed")
        raise HTTPException(
            status_code=502,
            detail="The AI service had a problem. Please try again.",
        )
    return { "reply": str(result["messages"][-1].text)}

app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")