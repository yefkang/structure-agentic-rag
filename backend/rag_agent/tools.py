import re
from common.database import knowledge_col
from langchain.tools import tool
from typing import List, Dict, Any
import json
import time
import sys
import threading

# --- Core Tool Functions and Tool Definitions ---

class ThinkingTimer:
    def __init__(self, message="🤔 [thinking] Retrieval content analysis..."):
        self.message = message
        self.stop_running = False
        self.start_time = 0
        self.thread = None

    def _animate(self):
        """Background thread: Refresh time every 0.1 seconds"""
        while not self.stop_running:
            elapsed = time.time() - self.start_time
            sys.stdout.write(f"\r{self.message} ({elapsed:.1f}s)")
            sys.stdout.flush()
            time.sleep(0.1)

    def __enter__(self):
        """Triggered when entering the with statement"""
        self.start_time = time.time()
        self.stop_running = False
        # Starting background thread
        self.thread = threading.Thread(target=self._animate)
        self.thread.daemon = True 
        self.thread.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Triggered when exiting the with statement"""
        self.stop_running = True
        if self.thread:
            self.thread.join()
        
        elapsed = time.time() - self.start_time
        sys.stdout.write(f"\r{self.message}...         \n✅ Time: {elapsed:.2f}s\n")
        sys.stdout.flush()


def _upgrade_pattern(raw_pat: str, context_len=100) -> str:
    """Regular Expression Upgrade Helper Function"""
    regex_chars = {'\\', '^', '$', '*', '+', '?', '{', '}', '[', ']', '|', '(', ')'}
    if any(c in raw_pat for c in regex_chars):
        return raw_pat
    safe_keyword = re.escape(raw_pat)
    return f"[\\s\\S]{{0,{context_len}}}{safe_keyword}[\\s\\S]{{0,{context_len}}}"


def recall_node_data(node_ids_keys, doc_ids_keys):
    """MongoDB Reverse Lookup Helper Function"""
    node_cursor = knowledge_col.find({'_id': {'$in': list(node_ids_keys)}})
    node_data_map = {doc['_id']: doc for doc in node_cursor}

    related_node = {}
    for key, node_value in node_data_map.items():
        for sub_node in node_value.get('hierarchy', []):
            related_node[sub_node['node_id']] = None
    
    new_related_ids = set(related_node.keys()) - set(node_ids_keys)
    if new_related_ids:
        related_node_cursor = knowledge_col.find({'_id': {'$in': list(new_related_ids)}})
        related_node_data_map = {doc['_id']: doc for doc in related_node_cursor}
        node_data_map.update(related_node_data_map)

    doc_cursor = knowledge_col.find({'_id': {'$in': list(doc_ids_keys)}})
    doc_data_map = {}
    for doc in doc_cursor:
        doc_data_map[doc['_id']] = doc.get('content', "")

    return node_data_map, doc_data_map


# --- 2. Tool Definition (Logic Separation Mode) ---

# Tool Schema 
@tool
def explore_node_content_schema(node_id: str, patterns: List[str]):
    """
    Get the detailed content of a document node based on the node_id and the list of patterns.
    Use this tool when key entities, data, or content is missing or truncated in the reference information.

    Args:
        node_id (str): The ID of the target node (obtained from the Hierarchy).
        patterns (List[str]): 
            Can be complex regular expressions (e.g., "^[\\s\\S]{0,500}")
            or simple keywords (e.g., "management specification"), in which case the tool will automatically add a context window for them.
    """ 
    pass 


# Tool Logic (The actual executed function, receiving system parameters)
def explore_node_content_logic(node_id: str, patterns: List[str], node_map: Dict, doc_map: Dict) -> str:
    """
    Actual execution logic.
    Args:
        node_id, patterns: From the LLM
        node_map, doc_map: From the State cache
    """
    if isinstance(patterns, str):
        patterns = [patterns]

    node = node_map.get(node_id)
    if not node:
        print(f"Error: node_id '{node_id}' not found in cache or database.")
        return []

    # 1. Obtaining text range (or text span)
    doc_id = node.get('meta_data', {}).get('doc_id')
    doc_name = node.get('meta_data', {}).get('doc_name')
    full_node_text = ""
    
    # 2. Fetch full text from doc_map
    if doc_id and doc_id in doc_map:
        full_content = doc_map[doc_id]
        start = node.get('start_char_index', 0)
        end = node.get('end_char_index', len(full_content))
        full_node_text = full_content[start:end]
    else:
        # If the cache is empty, fall back to the node's own content field
        full_node_text = node.get('content', "")

    if not full_node_text:
        print("Warning: Node content is empty.")
        return []

    # 3. Regular Expression Matching
    combined_results = []
    for idx, raw_pat in enumerate(patterns):
        real_pat = _upgrade_pattern(raw_pat)
        try:
            matches = re.findall(real_pat, full_node_text, re.DOTALL)
            # Fault tolerance: Attempt to remove trailing whitespace before matching
            if not matches and real_pat.endswith("$"):
                 matches = re.findall(real_pat, full_node_text.rstrip(), re.DOTALL)

            if matches:
                unique_matches = list(set(matches))

                # Returning the matched text
                for match_text in unique_matches:
                    match_content = f"Source Document: {doc_name}, Chapter ID: {node_id}\nMatching Pattern: '{real_pat}'\nMatched Content: {match_text}"
                    combined_results.append(match_content)
                
        except re.error as e:
            print(f"❌ [Error: '{raw_pat}'] ---\n(Invalid Regex: {e})")

    if not combined_results:
        print(f"🚫 No matches found in node {node_id} for patterns: {patterns}")

    return combined_results


def concat_point_content(point):
    # Combined Attribute Text
    full_content = ""
    if len(point['meta_info']['headings']) > 0:
        headings_text = '\t|'.join(point['meta_info']['headings'])
        full_content += f"Heading Paths: {headings_text}\n"

    full_content += f"Knowledge Title: {point['title']}\n"
    if len(point['keywords']) > 0:
        keywords_text = ", ".join(point['keywords'])
        full_content += f"Keywords: {keywords_text}\n"   

    full_content += f"Original Content: {point['content']}\n"

    return full_content



def format_references(items, node_data_store):
    """
    Combined Retrieval Knowledge and Hierarchical Structure
    """
    formatted_ref_list = []
    for item in items:
        # Constructing Full Content Display
        meta_data = item['meta_info']['meta_data']

        display_content = ''

        # add source document
        if meta_data.get('doc_name', ''):
            display_content += f"Source Document: {meta_data.get('doc_name', '')}"

        if meta_data.get('doc_time', ''):
            display_content += f", Time: {meta_data.get('doc_time', '')}"

        if meta_data.get('doc_publisher', ''):
            display_content += f", Publisher: {meta_data.get('doc_publisher', '')}"

        if not display_content:
            display_content += "\n"
        
        if meta_data.get('doc_title',''):
            display_content += f"Source Document Title: {meta_data.get('doc_title','')}\n"

        if len(item['meta_info']['headings']) > 0:
            headings_text = ' | '.join(item['meta_info']['headings'])
            display_content += f"Source Heading Paths: {headings_text}\n"

        display_content += f"Knowledge Title: {item.get('title')}\n"
        display_content += f"Original Content: {item.get('content')}\n"


        milvus_hierarchy_list = item.get('meta_info', {}).get('hierarchy', [])
        hierarchy_display_lines = [json.dumps(k, ensure_ascii=False) for k in milvus_hierarchy_list]

        # hierarchy_display_lines = []
        # seen = set()
        # for m_node in milvus_hierarchy_list:
        #     target_id = m_node['node_id']
        #     full_node = node_data_store.get(target_id)
        #     tree_chain = full_node.get('hierarchy', [full_node]) if full_node else [m_node]
            
        #     for t_node in tree_chain:
        #         t_id = t_node.get('node_id', t_node.get('_id'))
        #         if t_id in seen: continue
        #         seen.add(t_id)
                
        #         simple = {
        #             "node_id": t_id,
        #             "heading": t_node.get('heading', t_node.get('node_heading', 'Unknown')),
        #             "level": t_node.get('level'),
        #             "type": t_node.get('node_type', 'node')
        #         }
        #         hierarchy_display_lines.append(json.dumps(simple, ensure_ascii=False))
        
        hierarchy_str = "\n".join(hierarchy_display_lines)
        block = f"**Snippet Content**:\n{display_content}\n**Snippet's Associated Structure in Source Document Hierarchy Hierarchy**:\n{hierarchy_str}"

        formatted_ref_list.append(block)

    return formatted_ref_list