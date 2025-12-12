import json
import os
import re
from pydantic import ValidationError
import asyncio
import time
import uuid

from langchain_openai import ChatOpenAI
from langchain_core.runnables import RunnableConfig

from common.configuration import Configuration
from data_agent.schemas import LLM_ExtractionOutput
from data_agent.tools import (
    process_chunks_to_final_kps, 
    split_markdown_into_chunks, 
    mount_points_to_structure,
    save_points_data,
    save_nodes_data,
    extract_meta_info,
    gen_doc_structure

)

from data_agent.state import OverallState
from data_agent.prompts import (
    extract_knowledge_points_prompt,
    generate_document_structure_prompt,
)

def parser_document(state:OverallState):
    """
    parse .md document
    """
    doc_path = state['doc_info']['doc_path']
    state['doc_info']['doc_name'] = os.path.basename(doc_path)
    state['doc_info']['doc_id'] = '-'.join(["doc",hex(int(time.time()))[2:], uuid.uuid4().hex[:8]])

    with open(doc_path, 'r', encoding='utf-8') as f:
        doc_content =  f.read()
        state['doc_info']['doc_content'] = doc_content
        
    return state



async def generate_document_structure(state: OverallState, config: RunnableConfig):
    """
    Use a large language model to convert a flat list of headings into a hierarchical JSON structure
    """
    configurable = Configuration.from_runnable_config(config)
    doc_content = state['doc_info']['doc_content']
    doc_name = state['doc_info']['doc_name']
    doc_id = state['doc_info']['doc_id']

    # extract meta data
    meta, doc_structure = await asyncio.gather(
        extract_meta_info(doc_name, doc_content, configurable),
        gen_doc_structure(doc_content, configurable)
    )

    meta_data = {
        'doc_id': doc_id,
        'doc_name': doc_name,
        'doc_title': meta.get('title', ''),
        'doc_time': meta.get('time', ''),
        'doc_publisher': meta.get('publisher', '')
    }

    return {'meta_data': meta_data, 'doc_structure': doc_structure}
                  
 

def split_chunks(state: OverallState, config: RunnableConfig):
    """
    Split the document into multiple chunks
    """
    configurable = Configuration.from_runnable_config(config)
    doc_info = state['doc_info']
    doc_structure = state['doc_structure']
    meta_data = state['meta_data']

    chunks, flat_structure = split_markdown_into_chunks(
        doc_info,
        doc_structure,
        meta_data,
        chunk_size=configurable.chunk_size,
        overlap_for_long_chunks=configurable.overlap_for_long_chunks
    )

    return {'chunks': chunks, "doc_node": flat_structure}


async def extract_points(state: OverallState, config: RunnableConfig):
    """
    Asynchronous map-reducer pattern, sending chunk content to the extract_chunk_points node
    """
    configurable = Configuration.from_runnable_config(config)

    llm = ChatOpenAI(
        model=configurable.base_model,
        base_url=configurable.base_url,
        api_key=os.getenv('OPENAI_API_KEY'),
    )

    llm = llm.bind(response_format={"type": "json_object"})

    semaphore = asyncio.Semaphore(configurable.concurrency_limit)
    tasks = []
    N = len(state['chunks'])
    print(f"\n⚡️ Currently processing {len(state['chunks'])} Chunks concurrently，with a maximum concurrency limit of {configurable.concurrency_limit} ...")
    for num, chunk in enumerate(state['chunks']):
        chunk_state = {
            'chunk': chunk,
            'doc_info': state['doc_info'],
            'chunk_num': f"{num} / {N}",
            'meta_data': state['meta_data']
        }
        tasks.append(extract_chunk_points(chunk_state, config, semaphore, llm))

    results = await asyncio.gather(*tasks)

    all_points = [point for sublist in results for point in sublist]

    print(f"\n🎉 [Success] A total of {len(all_points)} knowledge points have been extracted")
    return {'points': all_points}


async def extract_chunk_points(state: dict, config: dict, semaphore: asyncio.Semaphore, llm:ChatOpenAI):
    """
    [Asynchronous] Using the OpenAI model to extract one or more knowledge points from a complete chunk
    """
    async with semaphore:

        configurable = Configuration.from_runnable_config(config)
        json_schema = json.dumps(LLM_ExtractionOutput.model_json_schema(), indent=2)

        chunk = state['chunk']
        chunk_num = state['chunk_num']

        chunk_str = json.dumps(
            chunk.model_dump(mode='json'), 
            indent=2,
            ensure_ascii=False
            )

        prompt = extract_knowledge_points_prompt.format(json_schema=json_schema, chunk=chunk_str)

        try:
            print(f"\n🔄 Currently processing [{chunk_num}] Chunk ID: {chunk.chunk_id} ...")

            response = await llm.ainvoke(prompt)

            response_text = response.content
            cleaned_response = response_text.strip()

            cleaned_response = re.sub(r'[\x00-\x1f\x7f-\x9f]', ' ', cleaned_response)
            cleaned_response = cleaned_response.encode('utf-8', errors='ignore').decode('utf-8')
            response_dict = json.loads(cleaned_response)
            chunk_points = LLM_ExtractionOutput(**response_dict)

            struct_points = process_chunks_to_final_kps(chunk_points, state)

            return struct_points
        
        except (json.JSONDecodeError, ValidationError) as e:
            print(f"❌ [Error]: Parsing Chunk ID {chunk.chunk_id} error: {e}")
            return []
        
        except Exception as e:
            print(f"❌ [Error]: Parsing Chunk ID {chunk.chunk_id} error: {e}")
            return []

    

def struct_data(state: OverallState):
    """
    Perform final structural processing on the knowledge points and document structure
    """
    # doc_structure = state['doc_structure']
    points = state['points']
    flat_structure = state['doc_node']
    meta_data = state['meta_data']

    struct_node = mount_points_to_structure(flat_structure, points, meta_data)
    return {
        "doc_node": struct_node
    }



def save_data(state: OverallState, config: RunnableConfig):
    """
    Save knowledge point vectors to the vector database, and node information to MongoDB
    """
    # milvus
    configurable = Configuration.from_runnable_config(config)
    points = state['points']
    doc_structure= state['doc_structure']
    meta_data = state['meta_data']
    save_points_data(points, doc_structure, configurable)

    #mongodb
    doc_node = state['doc_node']
    doc_info = state['doc_info']

    save_nodes_data(doc_node, doc_info, configurable)

    print(f'\n\n✅ Data stored successfully')