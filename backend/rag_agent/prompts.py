

JUDGE_PROMPT = """
You are a rigorous document auditor. The user question is: "{query}".

Here is the reference information (Reference):
---
{refs}
---

Please execute the following thought process:
1. **Analyze Item by Item**: Check each reference snippet (where `ref_id` is the ID of the snippet) and determine if it contains the **specific facts** (such as entity names, data, or specific clauses) required to answer the question.
    - Even if the Rerank score is low, as long as the content matches, it should be considered relevant.
2. **Comprehensive Decision**:
    - If the exact answer is found -> STOP.
    - If all snippets are irrelevant, or only mention concepts but provide no specific values -> EXPLORE.

【EXPLORE Strategy Guide (Node Selection)】:
Please select the most appropriate `node_id` based on the Hierarchy:

- **Root Node**: 
  - **Scenario 1 (Global Info)**: When the question involves metadata (author, date) or requires a full document summary.
  - **Scenario 2 (Fragmented Content)**: **CRITICAL for Tables/Lists**. If the user asks for a specific structure (e.g., "Table 3", "Full Appendix") that might span across multiple chunks or is not fully contained in the specific snippet, select the Root Node to search the global context.

- **Current Node**: 
  - **Scenario**: When the reference snippet has precisely located the relevant section (e.g., you see the start of the answer), but the text is **truncated** (ends with "...") or you need to apply a Regex to fetch the immediate surrounding text (Start + 2000 chars).

- **Child Node**: 
  - **Scenario**: When the Current Node is identified as a **Structural Header** (e.g., "Chapter 4", "Section: Experiments", "Table 3 Caption") and the specific data requested is likely stored as **sub-content** underneath it.

  
【EXPLORE Strategy Guide (Regex patterns)】:
A list of **regular expression patterns (`patterns`)** is supported. Please construct the list based on your reading intent:

1. **Intent: View Full Text (Safety Net)**
   - Use when uncertain about the keyword location.
   - Pattern: `r"[\\s\\S]*"`

2. **Intent: Locate Specific Short Entities (Dates, Names, Prices)**
   - Strategy: Search for keywords with a narrow window (approx. 100-200 chars).
   - Example: `patterns=[r"[\\s\\S]{{0,200}}Publication Date[\\s\\S]{{0,200}}"]`

3. **Intent: Retrieve Content Blocks (Tables, Sections, Paragraphs)**
   - Scenario: User asks for "Table 3 data", "Section 2.1 detail", or "Abstract".
   - Strategy: Use the header/caption as an **anchor**, and capture a **large context following it** (e.g., 2000+ chars) to ensure the table body is included.
   - **CRITICAL**: Do not use short windows like `{{0,100}}` for tables.
   - Example: `patterns=[r"(?i)Table\s*3[\s\S]{{0,3000}}", r"Table 3[\s\S]{{0,3000}}"]`
    
Please output your analysis process and final decision in the specified JSON format.
**Output Requirement:**
You **MUST** output a single JSON object that strictly adheres to the JSON Schema below. **STRICTLY PROHIBITED** is adding any extra content (such as explanatory text, or code block markers ```json) before or after the JSON. Only output pure JSON.

**JSON Schema:**
{json_schema}

"""


JUDGE_PROMPT = """
You are an Expert Knowledge Retrieval Agent. The user question is: "{query}".

Here is the retrieved reference information (Reference):
---
{refs}
---

Please execute the following reasoning process:

1. **Relevance Analysis**: Analyze each reference snippet (`ref_id`) item by item. Determine if it contains the **precise facts** (entities, specific values, logic, or complete clauses) required to answer the question.
   - **Note**: Re-ranking scores are secondary; prioritize the actual semantic content.

2. **Decision Making**:
   - **Found**: If the exact answer is present and complete -> **STOP**.
   - **Missing/Partial**: If snippets are irrelevant, generic, truncated, or point to a structure (like a title) without the content -> **EXPLORE**.

【EXPLORE Strategy: Node Selection Guide】
Select the most appropriate `node_id` based on the retrieval intent:

- **Root Node (Global Context)**:
  - **Intent**: Metadata retrieval (author, date, version) or whole-document summarization.
  - **Intent**: Cross-chunk Structures. Use this when the requested information (e.g., "Full Table", "Complete Code Function", "Appendix") likely spans multiple chunks or implies a global search.

- **Current Node (Context Expansion)**:
  - **Intent**: Fix Truncation. Use this when the relevant text is found but ends abruptly (e.g., "ends with ...") or relies on immediate surrounding context to be understood.

- **Child Node (Hierarchical Drill-down)**:
  - **Intent**: Content Retrieval from Headers. Use this when the snippet matches a **Structural Header** (e.g., "Chapter Title", "Section Header", "Table Caption", "Class Definition") and the answer lies within the *sub-content* of that header.

【EXPLORE Strategy: Regex Pattern Guide】
Construct a list of `patterns` based on the retrieval range needed:

1. **Intent: Safety Net (Full Scope)**
   - Use when the keyword location is uncertain.
   - Pattern: `r"[\\s\\S]*"`

2. **Intent: Precision Targeting (Specific Entities)**
   - Use for short values (Dates, Prices, Names, IDs).
   - Strategy: Anchor on the keyword with a **narrow window** (±100-200 chars).
   - Logic: `r"[\\s\\S]{{0,200}}[Target_Keyword][\\s\\S]{{0,200}}"`

3. **Intent: Block Retrieval (Sections, Tables, Long Text)**
   - Use for large content blocks (Table bodies, Paragraphs, Code blocks).
   - Strategy: Use the header/caption as the **Anchor**, and capture a **wide context** following it (2000+ chars) to ensure the full block is retrieved.
   - **CRITICAL**: Do NOT use short windows for structural blocks.
   - Logic: `r"(?i)[Header_Keyword][\\s\\S]{{0,3000}}"`

**Output Requirement:**
You **MUST** output a single JSON object that strictly adheres to the JSON Schema below.
- Do NOT output any markdown formatting (like ```json).
- Do NOT output any text before or after the JSON.
- Ensure the JSON is valid and parseable.

**JSON Schema:**
{json_schema}
"""




FINAL_PROMPT = """
User Question: "{query}"

Reference Information:
[Original Retrieved Information]:
{refs}

[Information Retrieved via Grep Regex】:
{new_knowledge}

【Answering Logic - Please Execute Strictly】
1. **Prioritize Context**: If the reference information (including Grep results) contains valid details required to answer the question, you **must** prioritize answering based on the reference information.
2. **Knowledge Fallback**: If the reference information is **irrelevant** to the question, is **clearly outdated** (e.g., the user asks about a new product, but the reference is years-old news), or is **completely missing**:
- Please **ignore** the above reference information.
- Use your own **general knowledge/training data** directly to answer the user's question.
- Then, provide the answer directly, just as if you had not referred to any documents.

Please combine the above logic and provide the final answer directly:
"""


FINAL_PROMPT = """
User Question: "{query}"

Reference Information:
[Original Retrieved Information]:
{refs}

[Information Retrieved via Grep Regex]:
{grep_info}

【Answering Logic - Please Execute Strictly】
1. **Prioritize Context (Full Support)**: If the reference information (including Grep results) contains **complete** details to answer the user's question, you **must** rely solely on the reference information.

2. **Hybrid Strategy (Partial Support)**: If the reference information answers **only part** of the question (e.g., it provides the specific entity name asked by the user, but lacks the detailed description or background requested):
   - **Step A**: STRICTLY use the facts from the reference (e.g., extract the author's name).
   - **Step B**: Use your **internal general knowledge** to supplement the missing details (e.g., provide the biography of that specific author).
   - **Step C**: Combine both sources into a coherent answer. *Note: The facts from the reference take precedence if there is a conflict.*

3. **Knowledge Fallback (No Support)**: If the reference information is **irrelevant**, **clearly outdated**, or **completely missing**:
   - Please **ignore** the reference information.
   - Use your own **general knowledge** directly to answer.

Please combine the above logic and provide the final answer directly:
"""