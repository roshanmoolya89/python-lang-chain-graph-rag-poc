import os
from dotenv import load_dotenv
from pathlib import Path
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_chroma import Chroma

load_dotenv()

PERSIST_DIR = "chroma_db"

def get_vectorstore():
    embeddings = GoogleGenerativeAIEmbeddings(model=os.getenv("EMBED_MODEL"))

    if(Path(PERSIST_DIR).exists()):
        print("Loading Vector DB")
        return Chroma(persist_directory=PERSIST_DIR, embedding_function=embeddings)
    print("Building Vector DB....")
    docs = [
        Document(page_content=p.read_text(encoding="utf-8"), metadata={"source" : str(p)})
        for p in Path("data").rglob("*.md")
    ]
    splitter = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=100)
    chunks = splitter.split_documents(docs)
    return Chroma.from_documents(chunks, embedding=embeddings, persist_directory=PERSIST_DIR)

if __name__ == "__main__":
    vectorstore = get_vectorstore()
    print("chunks in DB:", vectorstore._collection.count())
    for r in vectorstore.similarity_search("what is the paper about?", k=3):
        print(r.page_content[:200], "\n---")