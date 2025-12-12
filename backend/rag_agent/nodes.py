import os
from typing import Literal
from langchain_openai import ChatOpenAI
from langchain_core.runnables import RunnableConfig

from common.configuration import Configuration
from rag_agent.state import (
    AgentState,
)
from rag_agent.prompts import (
    JUDGE_PROMPT,
    FINAL_PROMPT
)

import uuid
import json
from langchain.messages import  AIMessage

from rag_agent.tools import (
    concat_point_content, 
    recall_node_data, 
    format_references,
    explore_node_content_logic,
    ThinkingTimer
)

from common.database import embeddings, milvus_client
from rag_agent.schemas import PlanDecision


def retrieve_node(state: AgentState, config: RunnableConfig):
    """
    Step 1: Retrieve from Milvus -> MongoDB completion -> Format Prompt
    """
    config = Configuration.from_runnable_config(config)

    query = state["query"]
    print(f"🔍 [Retrieve] Starting retrieval...")
    
    # Milvus Search
    query_vector = embeddings.embed_query(query)
    res = milvus_client.search(
        collection_name=config.vector_collection_name,
        data=[query_vector],
        limit=config.limit,
        output_fields=["content", "title", "keywords", "meta_info"]
    )
    raw_hits = res[0]
    
    valid_hits = []
    for hit in raw_hits:
        entity = hit['entity']
        # Concatenate knowledge point attributes and original text
        full_text = concat_point_content(entity)
        entity['full_content'] = full_text 

        # Filter knowledge snippets based on similarity threshold
        if hit['distance'] > config.DISTANCE_THRESHOLD:
            valid_hits.append(entity)

    items = valid_hits[:config.FINAL_TOP_K]

    node_ids = {}
    doc_ids = {}
    
    for entity in items:
        if 'hierarchy' in entity['meta_info']:
            for node in entity['meta_info']['hierarchy']:
                node_ids[node['node_id']] = None
        if 'meta_data' in entity['meta_info'] and 'doc_id' in entity['meta_info']['meta_data']:
            doc_ids[entity['meta_info']['meta_data']['doc_id']] = None
    
    # Retrieving structure and content information
    node_data_store, doc_data_store = recall_node_data(node_ids.keys(), doc_ids.keys())

    # Formatting reference snippet text
    formatted_ref = format_references(items, node_data_store)
    
    return {
        "formatted_references": formatted_ref,
        "node_data_map": node_data_store,
        "doc_data_map": doc_data_store
    }


def router_retrieve(state:AgentState):
    """
    Routing strategy: If retrieval is empty, answer directly
    """
    refs = state['formatted_references']
    if len(refs) == 0:
        return "generate"
    else:
        return "plan_and_decide"


def plan_node(state: AgentState, config:RunnableConfig):
    """
    Step 2: Intent Judgment (Analysis -> Decision)
    """
    query = state["query"]
    refs = state["formatted_references"]

    config = Configuration.from_runnable_config(config)

    refs_str = ''
    for ref_id, ref in enumerate(refs):
        refs_str += f'\nref_id:{ref_id}\n' + ref

    json_schema = json.dumps(PlanDecision.model_json_schema(), indent=2)

    prompt = JUDGE_PROMPT.format(query=query, refs=refs_str, json_schema=json_schema)
    
    # Calling LLM (Forced structured output)
    llm = ChatOpenAI(
        model=config.base_model, 
        base_url=config.base_url, 
        api_key=os.getenv('OPENAI_API_KEY'), 
        temperature=0.1
    )
    
    llm = llm.bind(response_format={"type": "json_object"})
    
    valid_refs = []
    try:
        with ThinkingTimer("🤔 [thinking] Retrieval content analysis..."):
            response = llm.invoke(prompt)
            
            decision = json.loads(response.content)
            decision = PlanDecision(**decision)

        print("\n📊 Reference snippet relevance analysis:")
        for analysis in decision.analyses:
            symbol = "✅" if analysis.is_relevant else "❌"
            print(f"   {symbol} [Ref: {analysis.ref_id}] Score:{analysis.relevance_score} | Reason: {analysis.reasoning[:50]}...")

            if analysis.is_relevant:
                valid_refs.append(refs[int(analysis.ref_id)])

        print(f"📝 Overall Conclusion: {decision.conclusion}")
        print(f"🚦 Final Decision: {decision.final_action}\n")

        if decision.final_action == "EXPLORE":

            target_node = decision.explore_node_id
            if not target_node and decision.analyses:
                 best_node = max(decision.analyses, key=lambda x: x.relevance_score)
                 target_node = best_node.node_id
            
            tool_call_id = str(uuid.uuid4())
            tool_msg = AIMessage(
                content=decision.conclusion,
                tool_calls=[{
                    "name": "explore_node_content_schema", 
                    "args": {
                        "node_id": target_node,
                        "patterns": decision.explore_patterns or [query] 
                    },
                    "id": tool_call_id
                }]
            )
            return {"messages": [tool_msg],
                    "formatted_references": valid_refs }
            
        else:
            # STOP
            return {"messages": [AIMessage(content="INFO_SUFFICIENT")],
                    "formatted_references": valid_refs }

    except Exception as e:
        print(f"❌ Structured parsing failed: {e}")
        return {"messages": [AIMessage(content="INFO_SUFFICIENT")],
                "formatted_references": valid_refs}




def execute_tools_node(state: AgentState):
    """
    Step 3: Execute tool and format result
    """
    print("🛠️ [Tools] Executing exploration task...")
    last_message = state["messages"][-1]

    node_map = state['node_data_map']
    doc_map = state['doc_data_map']


    # Constructing input format required for ToolNode, manually executing tool calls
    grep_info = []
    if last_message.tool_calls:
        for tool_call in last_message.tool_calls:
            if tool_call['name'] == 'explore_node_content_schema':
                args = tool_call['args']

                n_id = args.get('node_id')
                pats = args.get('patterns')
                
                print(f"  ▶️ Calling Logic: ID={n_id}, Patterns={pats}")
                
                # Calling logic function (injecting system parameters)
                try:
                    res_text_list = explore_node_content_logic(
                        node_id=n_id,
                        patterns=pats,
                        node_map=node_map,
                        doc_map=doc_map,
                    )
                    grep_info.extend(res_text_list)
                except Exception as e:
                    print(f"❌ [explore] Error executing logic: {e}")

    # Store tool results in grep_info
    return {"grep_info": grep_info}



def generate_node(state: AgentState, config: RunnableConfig):
    """
    Step 4: Generating final answer
    """

    configural = Configuration.from_runnable_config(config)

    query = state["query"]
    refs = ''
    for idx, data in enumerate(state["formatted_references"]):
        refs += f'[ref_{idx}] {data}\n\n' 
    
    grep_info = '\n\n'.join(state.get("grep_info", []))
    
    print("🚀 [Generate] Generating final answer...")
    
    prompt = FINAL_PROMPT.format(query=query, refs=refs, grep_info=grep_info)

    llm = ChatOpenAI(
        model=configural.base_model, 
        base_url=configural.base_url, 
        api_key=os.getenv('OPENAI_API_KEY'), 
        temperature=0.1,
    )
    full_response = ''
    print("✅ Answer:")
    for chunk in llm.stream(prompt, config=config):
        print(chunk.content, end="", flush=True)

        full_response += chunk.content

    print('\n\n')

    return {"final_answer": full_response}


def router(state: AgentState) -> Literal["generate", "execute_tools"]:
    """
    Routing strategy: Choose to generate answer directly or execute tool
    """
    messages = state["messages"]
    last_message = messages[-1]
    
    if last_message.tool_calls:
        print(f"🚀 [Router] Decision: Explore (Trigger {len(last_message.tool_calls)} tasks)")
        return "execute_tools"
    else:
        print("🚀 [Router] Decision: Stop (Information is sufficient)")
        return "generate"




