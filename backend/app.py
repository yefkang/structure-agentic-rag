import uvicorn
import json
import os
import shutil
import uuid
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import AsyncGenerator

from rag_agent.graph import graph as rag_graph
from data_agent.graph import graph as data_graph

app = FastAPI(title="Knowledge Agent API")


UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    query: str

class IngestRequest(BaseModel):
    filename: str

async def chat_event_generator(query: str) -> AsyncGenerator[str, None]:
    inputs = {"query": query}
    try:
        async for event in rag_graph.astream_events(inputs, version="v1"):
            metadata = event.get("metadata", {})
            current_node = metadata.get("langgraph_node", "")
            event_type = event["event"]
            event_name = event.get("name", "")

            if current_node in ["retrieve", "plan_and_decide", "execute_tools", "generate"]:
                if event_type == "on_chain_start" and event_name == current_node:
                    yield json.dumps({"type": "status", "node": current_node, "status": "start"}, ensure_ascii=False) + "\n"
                
                if event_type == "on_chain_end" and event_name == current_node:
                    yield json.dumps({"type": "status", "node": current_node, "status": "complete"}, ensure_ascii=False) + "\n"
                    
                    if current_node in ["retrieve", "plan_and_decide"]:
                        outputs = event["data"].get("output")
                        if outputs and "formatted_references" in outputs:
                            yield json.dumps({"type": "citations", "data": outputs["formatted_references"]}, ensure_ascii=False) + "\n"

            if event_type == "on_chat_model_stream" and current_node == "generate":
                chunk = event["data"].get("chunk")
                if chunk and chunk.content:
                     yield json.dumps({"type": "answer", "content": chunk.content}, ensure_ascii=False) + "\n"

    except Exception as e:
        yield json.dumps({"type": "answer", "content": f"⚠️ Error: {str(e)}"}, ensure_ascii=False) + "\n"

# --- 2. data  ---
async def ingest_event_generator(filepath: str) -> AsyncGenerator[str, None]:
    """
    Monitoring the execution process of the Data Agent.
    Assuming the nodes of the Data Agent include: 'load_data', 'split_text', 'store_milvus', 'store_mongo' 
    """
    doc_info = {'doc_path': filepath}
    inputs = {'doc_info': doc_info}
    
    try:
        yield json.dumps({"type": "log", "content": f"🚀 Start processing the file: {os.path.basename(filepath)}"}, ensure_ascii=False) + "\n"

        async for event in data_graph.astream_events(inputs, version="v1"):
            metadata = event.get("metadata", {})
            current_node = metadata.get("langgraph_node", "")
            event_type = event["event"]
            event_name = event.get("name", "")


            if current_node and event_type == "on_chain_start" and event_name == current_node:
                yield json.dumps({
                    "type": "progress",
                    "node": current_node,
                    "status": "running",
                    "message": f"Executing node: {current_node}..."
                }, ensure_ascii=False) + "\n"

            if current_node and event_type == "on_chain_end" and event_name == current_node:
                yield json.dumps({
                    "type": "progress",
                    "node": current_node,
                    "status": "completed",
                    "message": f"✅ Node completed: {current_node}"
                }, ensure_ascii=False) + "\n"
                
                # output = event["data"].get("output")
        
        yield json.dumps({"type": "log", "content": "🎉 All processing workflows have been completed! The data has been stored in the database"}, ensure_ascii=False) + "\n"
        yield json.dumps({"type": "done", "status": "success"}, ensure_ascii=False) + "\n"

    except Exception as e:
        yield json.dumps({"type": "log", "content": f"❌ Processing error: {str(e)}"}, ensure_ascii=False) + "\n"
        yield json.dumps({"type": "done", "status": "error"}, ensure_ascii=False) + "\n"


# --- API Endpoints ---

@app.post("/chat")
async def chat(request: ChatRequest):
    return StreamingResponse(chat_event_generator(request.query), media_type="application/x-ndjson")

@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    """Uploading file to the server."""
    try:
        # unique_filename = f"{uuid.uuid4()}_{file.filename}" 
        file_path = os.path.join(UPLOAD_DIR, file.filename)
        
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        return {"filename": file.filename, "filepath": os.path.abspath(file_path), "message": "Upload successful"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/ingest")
async def ingest_data(request: IngestRequest):
    """Triggering the data collection and compilation process"""
    file_path = os.path.join(os.getcwd(), UPLOAD_DIR, request.filename)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found")
        
    return StreamingResponse(ingest_event_generator(file_path), media_type="application/x-ndjson")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)