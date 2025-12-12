from rag_agent.graph import graph

if __name__ == "__main__":

    query_text = "deepseek ocr"
    
    inputs = {"query": query_text}
    
    print(f"🎬 Starting Agent Process... \n🔍 Query: {query_text}")

    response = graph.invoke(inputs)