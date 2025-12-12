from langchain_text_splitters import RecursiveCharacterTextSplitter
from data_agent.schemas import ChunkProperty, StructKnowledgePoint, SemanticUnit
import re
from typing import List, Dict, Any
import uuid
from langchain_openai import ChatOpenAI
from common.configuration import Configuration
from data_agent.prompts import format_response_prompt, meta_info_prompt, generate_document_structure_prompt
import os
import time
import json
import yaml
from pymilvus import DataType
from pymongo.errors import BulkWriteError
from common.database import milvus_client, mongo_client, embeddings


# Format and clean the YAML/JSON text output from the large language model
async def format_response_with_llm(text: str, error_message: str, type: str, configurable: Configuration) -> str:
    prompt = format_response_prompt.format(text=text, error_message=error_message, type=type)
    llm = ChatOpenAI(
        model = configurable.base_model,
        base_url = configurable.base_url,
        api_key = os.getenv('OPENAI_API_KEY'),
        temperature=0.1
    )
    response = await llm.ainvoke(prompt)
    return response.content



async def extract_meta_info(document_name: str, document_content: str, configurable: Configuration) -> dict:

    # if content more than 1000, clip
    if len(document_content) > 1000:
        document_content = document_content[:500] + "\n......\n" + document_content[-500:]

    prompt = meta_info_prompt.format(source_document_name=document_name, document_content=document_content)
    llm = ChatOpenAI(
        model = configurable.base_model,
        base_url = configurable.base_url,
        api_key = os.getenv('OPENAI_API_KEY'),
        temperature=0.1
    )
    response = await llm.ainvoke(prompt)
    try:
        meta_data = json.loads(response.content)
        return meta_data
    except:
        return None
    


async def gen_doc_structure(doc_content:str, configurable: Configuration ):

    heading_list = extract_headings(doc_content)
    # print(heading_list)
    prompt = generate_document_structure_prompt.format(heading_list=json.dumps(heading_list, indent=2))

    llm = ChatOpenAI(
        model=configurable.base_model,
        base_url=configurable.base_url,
        api_key=os.getenv('OPENAI_API_KEY'),
        temperature=0.1
    )

    retry_limit = 3
    retry_count = 0

    doc_structure = {}

    while retry_count < retry_limit:
    
        # 4. Calling API and Processing Response
        print(f"🚀 [LLM Start] Calling {configurable.base_model} to generate document structure...")
        try:
            response = await llm.ainvoke(prompt)
            
            # Use yaml.safe_load() to safely parse a YAML string into a Python object
            yaml_text = clean_yaml_text(response.content)
            try:
                doc_structure = yaml.safe_load(yaml_text)
                
                # print(json.dumps(json_response, indent=2, ensure_ascii=False))
                print(f"✅ [Success] Document structure generated")
                return doc_structure

            except yaml.YAMLError as e:
                print(f"❌ Large model failed to parse the document structure YAML, attempting a repair strategy...")
                yaml_text = await format_response_with_llm(
                    text=yaml_text,
                    error_message=e,
                    configurable=configurable,
                    type='yaml'
                )
                doc_structure = yaml.safe_load(yaml_text)
                
                # json_response['document_path'] = state['doc_path']
                print(f"✅ [Success] Repair successful, document structure generated")
                return doc_structure
            

        except json.JSONDecodeError:
            print("❌ [Failure] Large model failed to parse the document structure JSON")
            retry_count += 1
            print(f"🔧 [Repair] Attempting retry {retry_count} call...")

        except Exception as e:
            print(f"❌ [Failure] An error occurred while calling the large model API: {e}")
            retry_count += 1
            print(f"🔧 [Repair] Attempting retry {retry_count} call...")
                  
    return doc_structure




# Clean up YAML content
def clean_yaml_text(text: str) -> str:
    text = re.sub(r'^```yaml\s*|^```\s*|```\s*$', '', text.strip(), flags=re.MULTILINE)
    text = text.replace('“', '"').replace('”', '"')
    text = text.replace('：', ':')
    text = text.replace('\t', '  ')
    text = text.replace('\r\n', '\n')

    text = re.sub(r':"([^"]*")([^"]*)"$', r":'\1\2'", text)
    return text


def _normalize_heading(heading: str) -> str:
    """
    Intelligently extract the clean title text from a numbered heading string.

    This function can handle a variety of complex numbering and delimiter scenarios:

    - Numbering composed of digits and dots (e.g., "1.", "1.1", "2.1.3")

    - Markdown-style numbering (e.g., "##", "### ")

    - Various delimiters between the number and the title (e.g., multiple spaces, tabs)

    - Cases where the number and title are adjacent (e.g., "1.1Title of the Chapter")

    - Cases where the title itself contains numbers (e.g., "Chapter 5 Annual Report 2024")

    Args: heading: The original heading string.

    Returns: The cleaned, pure title text.
    """
    if not isinstance(heading, str) or not heading:
        return ""

    prefix_pattern = re.compile(r'^(?:(?:[\s#]*(\d+\.)*\d+)|[#]+)?[\s\.]*')
    clean_title = prefix_pattern.sub('', heading, count=1)

    clean_title = re.sub(r'\$\$.*?\$\$', '', clean_title)
    clean_title = re.sub(r'\$.*?\$', '', clean_title)
    clean_title = re.sub(r'\\\[.*?\\\]', '', clean_title)
    clean_title = re.sub(r'\\\(.*?\\\)', '', clean_title)
    clean_title = re.sub(r'[^\u4e00-\u9fff\u3400-\u4dbf\w]', '', clean_title)

    return clean_title.strip()



def _calculate_char_jaccard_similarity(str1: str, str2: str) -> float:
    """
    Calculate the Jaccard similarity between two strings based on their character sets. 
    Similarity = (Size of Intersection) / (Size of Union)
    """
    set1 = set(str1)
    set2 = set(str2)
    
    intersection = set1.intersection(set2)
    union = set1.union(set2)
    
    if not union:
        return 0.0

    return len(intersection) / len(union)



def process_chunks_to_final_kps(chunk_points: dict, state: dict):
    """
    Generate structured knowledge points
    """
    chunk = state['chunk']
    meta_data = state['meta_data']
    all_final_kps = []
    if chunk_points.knowledge_points:
        print(f"✅ [Success] Extracted {len(chunk_points.knowledge_points)} knowledge points from Chunk {chunk.chunk_id}")

        for extracted_kp in chunk_points.knowledge_points:
            final_kp = StructKnowledgePoint(
                knowledge_point_id='-'.join(["kp",hex(int(time.time()))[2:], uuid.uuid4().hex[:8]]),
                title=extracted_kp.title,
                summary=extracted_kp.summary,
                raw_content=extracted_kp.raw_content,
                keywords=extracted_kp.keywords,
                properties=extracted_kp.properties,
                headings=extracted_kp.headings, 
                hierarchy=[],
                meta_data=meta_data,
            )
            
            all_final_kps.append(final_kp)
    
    return all_final_kps



def extract_headings(doc_content: str) -> list:

    """
    Extract the document's heading list
    """
    titles = []
    title_pattern = r'^(#{1,6})\s+(.+)$'
    try:
        for line_num, line in enumerate(doc_content.splitlines(), 1):
            line = line.strip()
        
            if not line:
                continue
            
            match = re.match(title_pattern, line)
            if match:
                title_level = len(match.group(1))  
                title_text = match.group(2).strip()  

                title_text = re.sub(r'\$\$.*?\$\$', '', title_text)
                title_text = re.sub(r'\$.*?\$', '', title_text)
                title_text = re.sub(r'\\\[.*?\\\]', '', title_text)
                title_text = re.sub(r'\\\(.*?\\\)', '', title_text)
                
                # Reconstruct the heading, ensuring consistent formatting (only one space after #)
                formatted_title = f"{'#' * title_level} {title_text}"
                titles.append(formatted_title)
   
        return titles
    
    except Exception as e:
        print(f"Error reading file: {e}")
        return []
    

def create_document_index_with_ranges(
    doc_structure: Dict[str, Any],
    doc_info: dict,
    meta_data: dict,
    similarity_threshold: float = 0.9
) -> List[Dict[str, Any]]:
    
    # 1. Get the flattened structure with Levels
    flat_map = _flatten_doc_structure(doc_structure, doc_info, meta_data=meta_data)
    logical_nodes = list(flat_map.values())

    markdown_text = doc_info['doc_content']

    # 2. Extract the positions of the original text headings
    headings_from_raw_text = []
    pattern = re.compile(r'^\s*(#+)\s+(.*)', re.MULTILINE)

    for match in pattern.finditer(markdown_text):
        raw_heading_text = match.group(2).strip()
        start_position = match.start()
        headings_from_raw_text.append({
            "raw_text": raw_heading_text,
            "normalized": _normalize_heading(raw_heading_text),
            "start_pos": start_position,
            "match_object": match
        })

    # 3. Matching Logic (Logic Node <-> Original Heading)
    matched_nodes = [] 
    document_index = [] 

    for raw_h in headings_from_raw_text:
        target_node = None
        
        # Exact matching
        for node in logical_nodes:
            if not node["is_matched"] and node["normalized_heading"] == raw_h["normalized"]:
                target_node = node
                break
        
        # Fuzzy matching
        if not target_node:
            best_score = -1
            best_candidate = None
            for node in logical_nodes:
                if not node["is_matched"]:
                    score = _calculate_char_jaccard_similarity(raw_h["normalized"], node["normalized_heading"])
                    if score > similarity_threshold and score > best_score:
                        best_score = score
                        best_candidate = node
            if best_candidate:
                target_node = best_candidate

        if target_node:
            target_node["is_matched"] = True
            target_node["start_char_index"] = raw_h["start_pos"]
            target_node["matched_raw_heading"] = raw_h["raw_text"]
            matched_nodes.append(target_node)

            document_index.append({
                "raw_heading": raw_h["raw_text"],
                "path": target_node["path"],
                "position": raw_h["start_pos"],
            })
        else:
            document_index.append({
                "raw_heading": raw_h["raw_text"],
                "path": None,
                "position": raw_h["start_pos"],
            })


    # 4. Calculate the End Position based on the Level
    
    matched_nodes.sort(key=lambda x: x["start_char_index"])
    total_text_len = len(markdown_text)
    
    for i in range(len(matched_nodes)):
        current_node = matched_nodes[i]
        current_level = current_node["level"]
        
        found_boundary = False
        
        # Look ahead
        for j in range(i + 1, len(matched_nodes)):
            compare_node = matched_nodes[j]
            compare_level = compare_node["level"]
            
            if compare_level <= current_level:
                current_node["end_char_index"] = compare_node["start_char_index"]
                found_boundary = True
                break
        
        if not found_boundary:
            current_node["end_char_index"] = total_text_len

    return flat_map, document_index



def split_markdown_into_chunks(
    doc_info: dict,
    doc_structure: dict,
    meta_data: dict, 
    chunk_size: int = 2000,
    overlap_for_long_chunks: int = 200 
) -> list[dict]:
    """
    Perform a precise hybrid chunking strategy on the Markdown text.
    Package as many semantic units as possible without exceeding the `chunk_size` limit.
    """
    # 1. Create a document heading index
    doc_content = doc_info['doc_content']
    flat_structure, headings_with_pos = create_document_index_with_ranges(doc_structure, doc_info, meta_data)
    
    # 2. If no headings are available, degrade to simple fixed-size chunking
    if not headings_with_pos:
        print("Warning: No Markdown headings found in the document. Degenerating to simple fixed-size chunking.")
        text_splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=overlap_for_long_chunks)
        chunks_text = text_splitter.split_text(doc_content)
        return [ChunkProperty(**{"chunk_id": f"chunk_{i}_{uuid.uuid4().hex[:8]}", "content": text, "headings": [doc_structure.get("document_title", "Unknown")]}) for i, text in enumerate(chunks_text)]
    

    # 3. Build a list of semantic units
    semantic_units = []
    first_heading_pos = headings_with_pos[0]['position']
    if first_heading_pos > 0:
        prologue_text = doc_content[:first_heading_pos].strip()
        if prologue_text:
            semantic_units.append(SemanticUnit(
                heading=doc_structure.get("document_title", "Prologue"),
                content=prologue_text
            ))

    for i, current_heading in enumerate(headings_with_pos):
        start_pos = current_heading['position']
        end_pos = len(doc_content)
        if i + 1 < len(headings_with_pos):
            end_pos = headings_with_pos[i+1]['position']
        
        content = doc_content[start_pos:end_pos].strip()
        heading_path = current_heading['path'] if current_heading['path'] is not None else current_heading['raw_heading']
        
        if content:
            semantic_units.append(SemanticUnit(
                heading=heading_path,
                content=content,
            ))

    final_chunks = []
    chunk_counter = 0
    unit_idx = 0
    
    while unit_idx < len(semantic_units):
        current_unit = semantic_units[unit_idx]

        # --- Handling of extra-long chapters ---
        if current_unit.length > chunk_size:
            text_splitter = RecursiveCharacterTextSplitter(
                chunk_size=chunk_size,
                chunk_overlap=overlap_for_long_chunks,
            )
            
            parts = current_unit.content.split('\n', 1)
            raw_heading = parts[0]
            body_content = parts[1] if len(parts) > 1 else ""

            if body_content:
                sub_chunks_content = text_splitter.split_text(body_content)
                for sub_chunk_content in sub_chunks_content:
                    # Re-attach the heading to the beginning of each sub-chunk
                    final_text = f"{raw_heading}\n\n{sub_chunk_content}"
                    final_chunks.append(ChunkProperty(
                        chunk_id= f"chunk_{chunk_counter}_{uuid.uuid4().hex[:8]}",
                        content= final_text,
                        headings= [current_unit.heading]  
                    ))
                    chunk_counter += 1
            else: 
                 final_chunks.append(ChunkProperty(
                        chunk_id= f"chunk_{chunk_counter}_{uuid.uuid4().hex[:8]}",
                        content= raw_heading,
                        headings= [current_unit.heading]  
                 ))
                 chunk_counter += 1
            
            unit_idx += 1
            continue

        # --- Normal combination logic ---
        current_chunk_units = [current_unit]
        current_length = current_unit.length
        
        # Pre-read forward
        next_unit_idx = unit_idx + 1
        while next_unit_idx < len(semantic_units):
            next_unit = semantic_units[next_unit_idx]
            
            if next_unit.length > chunk_size:
                break
                
            if current_length + next_unit.length + 2 > chunk_size: # +2 for newline separators
                break

            current_chunk_units.append(next_unit)
            current_length += next_unit.length + 2
            next_unit_idx += 1
        
        # Construct the final chunk text and context
        final_text = "\n\n".join([unit.content for unit in current_chunk_units])
        all_heading_paths = []
        for unit in current_chunk_units:
            if unit.heading not in all_heading_paths:
                all_heading_paths.append(unit.heading)

        final_chunks.append(ChunkProperty(
            chunk_id=f"chunk_{chunk_counter}_{uuid.uuid4().hex[:8]}",
            content=final_text,
            headings= all_heading_paths
        ))
        chunk_counter += 1
        unit_idx = next_unit_idx

    return final_chunks, flat_structure



def _flatten_doc_structure(doc_structure: Dict[str, Any], doc_info: Dict[str, Any], meta_data) -> Dict[str, Any]:
    """
    Flatten the document structure, adding a 'level' field during the flattening process to record the hierarchy.
    """
    structure = doc_structure.get('document_structure', [])
    # doc_name = os.path.basename(doc_structure.get('document_path', ''))

    # doc_id = doc_info['doc_id']
    # doc_name = doc_info['doc_name']
    
    base_meta_data = meta_data
    flat_map = {}

    init_start_pos = 0
    init_end_pos = len(doc_info['doc_content'])

    # Document Title as Level 0
    document_title = meta_data.get('doc_title', '')
    if document_title:

        root_child_paths = [node.get('heading') for node in structure if node.get('heading')]
        # key_document_title = " - " + document_title
        key_document_title = document_title
        
        flat_map[key_document_title] = {
            "node_heading": document_title,
            "node_id": '-'.join(["document", hex(int(time.time()))[2:], uuid.uuid4().hex[:8]]),
            "knowledge_point_ids": [],
            "hierarchy": [],
            "path": key_document_title,
            "child_paths": root_child_paths,
            "meta_data": base_meta_data.copy(),
            "start_char_index": init_start_pos,
            "end_char_index": init_end_pos,
            "matched_raw_heading": None,
            "normalized_heading": _normalize_heading(document_title),
            "is_matched": False,
            "level": 0  
        }


    # Recursively process the tree, passing the level
    def _flatten_tree(nodes: List[Dict[str, Any]], current_path: List[str], current_level: int):
        for node in nodes:
            heading = node.get('heading', '')
            if not heading: continue
            
            new_path_list = current_path + [heading]
            path_string = "/".join(new_path_list)
            
            child_list = node.get('children', [])
            child_paths = []
            for child in child_list:
                child_heading = child.get('heading')
                if child_heading:
                    child_path = f"{path_string}/{child_heading}"
                    child_paths.append(child_path)

            if path_string not in flat_map:
                flat_map[path_string] = {
                    "node_heading": heading,
                    "node_id": '-'.join(["heading", hex(int(time.time()))[2:], uuid.uuid4().hex[:8]]),
                    "knowledge_point_ids": [],
                    "hierarchy": [],
                    "path": path_string,
                    "child_paths": child_paths,
                    "meta_data": base_meta_data.copy(),
                    "start_char_index": init_start_pos,
                    "end_char_index": init_end_pos,
                    "matched_raw_heading": None,
                    "normalized_heading": _normalize_heading(heading),
                    "is_matched": False,
                    "level": current_level 
                }
            
            if node.get('children'):
                _flatten_tree(node['children'], new_path_list, current_level + 1)

    # First-level headings in the tree structure start from Level 1
    _flatten_tree(structure, [], 1)
    return flat_map



def mount_points_to_structure(flat_structure: Dict[str, Any], points: List[StructKnowledgePoint], meta_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Attach the knowledge points to the document structure
    """
    document_title = meta_data.get('doc_title', '')

    for point in points:
        if 'headings' not in point.model_fields or not point.headings:
            continue

        knowledge_point_id = point.knowledge_point_id
        point_headings = point.headings
        hierarchy = []

        # add root node
        key_document_title =  document_title
        if flat_structure.get(key_document_title, ''):
            root_node_id = flat_structure[key_document_title]['node_id']
            root_heading = flat_structure[key_document_title]['node_heading']

            hierarchy.append({
                        "level": 0,
                        "heading": root_heading,
                        "node_id": root_node_id,
                        "node_type": "root node"
                    })

        for point_heading in point_headings:
            if point_heading in flat_structure:
                if knowledge_point_id not in flat_structure[point_heading]['knowledge_point_ids']:
                    flat_structure[point_heading]['knowledge_point_ids'].append(knowledge_point_id)

                item = flat_structure[point_heading]
                hierarchy.append({
                    "level": item['level'],
                    "heading": point_heading,
                    "node_id": item['node_id'],
                    "node_type": "current node"
                })
        point.hierarchy = hierarchy


    root_id = None
    document_title = ''
    for index, (path, item) in enumerate(flat_structure.items()):
        hierarchy = []

        if index == 0 and 'document' in item['node_id']:
            # root
            root_id = item['node_id']
            document_title = item['node_heading']

        if document_title:
            hierarchy.append({
                "level": 0,
                "heading": document_title,
                "node_id": root_id,
                "node_type": "root node"
            })

        path_parts = path.split('/')

        if len(path_parts) - 1 > 0:
            node_type = "parent node"
            parent_heading = '/'.join(path_parts[:-1])
            if parent_heading in flat_structure:
                hierarchy.append({
                    "level": flat_structure[parent_heading]['level'],
                    "heading": parent_heading,
                    "node_id": flat_structure[parent_heading]['node_id'],
                    "node_type": node_type
                })

        node_type = "current node"
        hierarchy.append({
            "level": item['level'],
            "heading": item['node_heading'] if index ==0 else path,
            "node_id": item['node_id'],
            "node_type": node_type
        })

        if item['child_paths']:
            for child_path in item['child_paths']:
                if child_path in flat_structure:
                    hierarchy.append({
                        "level": flat_structure[child_path]['level'],
                        "heading": child_path,
                        "node_id": flat_structure[child_path]['node_id'],
                        "node_type": "children node"
                    })

        item['hierarchy'] = hierarchy

    return flat_structure


def generate_embedding(text: str) -> List[float]:
    """
    Generate the vector representation of the text
    """
    try:
        # embeddings = OllamaEmbeddings(model='qwen3-embedding:0.6b')
        vec = embeddings.embed_query(text)
        return vec
    
    except Exception as e:
        print(f"❌ Error generating vector: {e}")
        return []


def batch_data(points: List[StructKnowledgePoint], doc_catalog: Dict, config: Configuration) -> list[dict]:
    """
    Batch the knowledge point data
    """
    max_content_length = config.max_content_length
    batch = []
    meta_data = {}
    root_hierarchy = []
    for kp_num, point in enumerate(points):

        if kp_num == 0:
            meta_data = point.meta_data
            if point.hierarchy and 'root' in point.hierarchy[0].get('node_type', ''):
                root_hierarchy.append(point.hierarchy[0])

        text_to_embed = ""
        # add source document
        if meta_data.get('doc_name', ''):
            text_to_embed += f"Source Document: {meta_data.get('doc_name', '')}"

        if meta_data.get('doc_time', ''):
            text_to_embed += f", Time: {meta_data.get('doc_time', '')}"

        if meta_data.get('doc_publisher', ''):
            text_to_embed += f", Publisher: {meta_data.get('doc_publisher', '')}"

        if not text_to_embed:
            text_to_embed += "\n"
        
        if meta_data.get('doc_title',''):
            text_to_embed += f"Source Document Title: {meta_data.get('doc_title','')}\n"

        if len(point.headings) > 0:
            headings_text = ' | '.join(point.headings)
            text_to_embed += f"Source Heading Paths: {headings_text}\n"

        text_to_embed += f"Knowledge Title: {point.title}\n"
        text_to_embed += f"Summary: {point.summary}\n"
        if len(point.keywords) > 0:
            keywords_text = ", ".join(point.keywords)
            text_to_embed += f"Key Words: {keywords_text}\n"   

        text_to_embed += f"Original Content: {point.raw_content}\n"

        if point.properties and len(point.properties) > 0:
            props_lines = []
            for p in point.properties:
                text = f"- {p.name}: {p.value}"
                if p.details:
                    text += f" ({p.details})"
                props_lines.append(text)
            props_text = "\n".join(props_lines)

            text_to_embed += f"Content attribute information:\n {props_text}\n"

        text_to_embed = text_to_embed[:config.embedding_max_length]

        # embedding
        embedding = generate_embedding(text_to_embed)
        if len(embedding) == 0:
            print(f"❌ Vectorization failed for knowledge point {point.knowledge_point_id}, skipping this data entry.")
            continue

        item = {
            "id": point.knowledge_point_id,
            "vector": embedding,
            "content": point.raw_content[:max_content_length],
            "embedded_text": text_to_embed,
            "title": point.title,
            "keywords": point.keywords,
            "meta_info": {
                "summary": point.summary,
                "headings": point.headings,
                "hierarchy": point.hierarchy,
                "meta_data": point.meta_data,
            }
        }
        batch.append(item)

    # add document catalog
    item_catalog = gen_doc_catalog(doc_catalog, meta_data, root_hierarchy)
    if item_catalog:
        batch.append(item_catalog)

    return batch


# generate document table kp
def gen_doc_catalog(doc_catalog: Dict, meta_data: Dict, root_hierarchy: List[Dict]):

    if 'document_structure' not in doc_catalog:
        return ''

    content = json.dumps(doc_catalog['document_structure'], indent=2, ensure_ascii=False)

    title = meta_data.get('doc_title', '') + " catalog"
    kp_id = '-'.join(["kp",hex(int(time.time()))[2:], uuid.uuid4().hex[:8]])
    keywords = ['catalog']
    headings = [meta_data.get('doc_title', '')]

    vec = generate_embedding(title)
    item = {
            "id": kp_id,
            "vector": vec,
            "content": content,
            "embedded_text": title,
            "title": title,
            "keywords": keywords,
            "meta_info": {
                "summary": '',
                "headings": headings,
                "hierarchy": root_hierarchy,
                "meta_data": meta_data,
            }
        }
    return item



def save_points_data(points: List[StructKnowledgePoint], doc_catalog: Dict, configurable: Configuration):
    """
    Store the knowledge data in the Milvus vector database
    """

    db_name = configurable.vector_db_name
    COLLECTION_NAME = configurable.vector_collection_name

    # client = MilvusClient(db_url, db_name=db_name)
    if db_name not in milvus_client.list_databases():
        milvus_client.create_database(db_name)
        print(f"✅ [Milvus] Database {db_name} created successfully")

    milvus_client.using_database(db_name)

    if COLLECTION_NAME not in milvus_client.list_collections():
        print(f"⚠️ Collection '{COLLECTION_NAME}' does not exist, creating now...")
        schema = milvus_client.create_schema(
            auto_id=False,
            enable_dynamic_field=True,
        )

        # Add field
        schema.add_field("id", DataType.VARCHAR, is_primary=True, max_length=128)
        schema.add_field("vector", DataType.FLOAT_VECTOR, dim=configurable.embedding_dimension)
        schema.add_field("content", DataType.VARCHAR, max_length=configurable.max_content_length)
        schema.add_field("embedded_text", DataType.VARCHAR, max_length=configurable.embedding_max_length)
        schema.add_field("title", DataType.VARCHAR, max_length=512)
        schema.add_field("keywords", DataType.ARRAY, element_type=DataType.VARCHAR, max_length=128, max_capacity=20)

        # Metadata JSON (stores complex structures like headings, hierarchy, meta_data, summary, etc.)
        schema.add_field(field_name="meta_info", datatype=DataType.JSON)

        # Create Index Parameters
        index_params = milvus_client.prepare_index_params()
        index_params.add_index(field_name="vector", index_type="IVF_FLAT", metric_type="COSINE", params={"nlist": 128})

        # Create collection
        milvus_client.create_collection(
            collection_name=COLLECTION_NAME,
            schema=schema,
            index_params=index_params
        )

    datas = batch_data(points, doc_catalog, configurable)


    print(f"🚀 Inserting a batch of {len(datas)} knowledge point data entries into the collection '{COLLECTION_NAME}' ...")
    insert_result = milvus_client.insert(collection_name=COLLECTION_NAME, data=datas)
    print(f"✅ Knowledge point data insertion complete. Insertion result: {insert_result}")


def batch_doc_nodes(doc_node: Dict[str, Any], doc_info: Dict[str, Any]) -> list[Dict[str, Any]]:
    """
    Store structured chapter information into MongoDB, processing data in batches.
    """
    batchs = []
    # 1. Document Information
    data = {
        '_id': doc_info['doc_id'],
        'source_document': doc_info['doc_name'],
        'content': doc_info['doc_content']
    }

    batchs.append(data)

    # 2. Node Information

    for key, item in doc_node.items():

        data = {
            '_id': item['node_id'],
            'node_heading': item['node_heading'],
            'start_char_index': item['start_char_index'],
            'end_char_index': item['end_char_index'],
            'level': item['level'],
            'meta_data': item['meta_data'],
            'knowledge_point_ids': item['knowledge_point_ids'],
            'hierarchy': item['hierarchy'],
        }

        batchs.append(data)

    return batchs


def save_nodes_data(doc_node: Dict[str, Any], doc_info: Dict[str, Any], configurable: Configuration):

    """
    Save structure information to MongoDB
    """

    db = mongo_client[configurable.mongo_db]          
    collection = db[configurable.mongo_collection_name] 

    doc_list = batch_doc_nodes(doc_node, doc_info)
    # Batch insert document and node data
    if doc_list:
        try:
            collection.insert_many(doc_list, ordered=False)
            print(f'✅ [mongodb] Inserted {len(doc_list)} node data entries')
        except BulkWriteError as bwe:
            print(f"‼️ [mongodb] Some inserions were successful, and some were duplicates")
            print(f"✅ [mongodb] Sucessfule insertion count: {bwe.details['nInserted']}")
            print(f"❌ [mongodb] Duplicate/Error count: {len(bwe.details['writeErrors'])}")