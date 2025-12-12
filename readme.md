# 🤖 Structure-Aware Agentic RAG

**基于 LangGraph 的智能体知识库问答系统**

[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Next.js](https://img.shields.io/badge/Frontend-Next.js-black?style=flat-square&logo=next.js&logoColor=white)](https://nextjs.org/)
[![LangChain](https://img.shields.io/badge/AI-LangChain-blue?style=flat-square)](https://langchain.com/)
[![LangGraph](https://img.shields.io/badge/Orchestration-LangGraph-orange?style=flat-square)](https://langchain-ai.github.io/langgraph/)

这是一个全栈 RAG（检索增强生成）应用，包含两个协同工作的 AI 智能体：**数据采编智能体**和**问答智能体**，核心策略：**以“知识点（KP）”为检索核心，以“文档结构”增强上下文项目**, 设计一套**结构感知（Structure-Aware）的Agentic RAG方案**，实现了基于文档结构的语义切分和复杂推理问答的完整闭环

---

## ✨ 核心特性

### 双智能体架构 (Dual Agent Architecture)
*   **Data Agent (数据采编)**: 负责处理非结构化数据。支持 Markdown上传，执行文档解析、结构化切分 (Structure Chunking)，并将向量存入 Milvus，元数据存入 MongoDB

<p align="center">
  <img src="resources/data_structure.png" width="40%" alt="数据结构架构图"><br>
  <em>图1: 数据结构示意图</em>
</p>


*   **RAG Agent (问答推理)**: 负责回答用户问题。包含 Retrieve (检索)、Plan (规划)、Execute (执行)、Generate (生成) 等节点，支持思维链展示。


<p align="center">
  <img src="resources/rag_agent.png" width="30%" alt="Agentic RAG"><br>
  <em>图2: Agentic RAG</em>
</p>


---

## 📂 目录结构

```bash
├── backend/                # 后端代码
│   ├── app.py              # FastAPI 入口
│   ├── data_agent/         # 数据采编智能体 Graph
│   ├── rag_agent/          # 问答智能体 Graph
│   ├── common/             # 数据库连接与配置
│   └── ...
├── frontend/               # 前端代码 (Next.js)
│   ├── app/                # 页面逻辑 (page.tsx)
│   ├── components/         # UI 组件
│   └── ...
├── start.py                # 一键启动脚本
└── README.md
```

---

## 🚀 快速开始

### 1. 环境准备

确保你的本地环境已安装：
*   Python 3.10+
*   Node.js 18+ (npm)
*   **数据库**: 需运行 Milvus 和 MongoDB。


### 2. 基本配置

```bash
backend/common/configuration.py # 配置模型信息
```

### 3. 一键启动 🌟

根目录提供了 `start.py` 脚本，可同时启动前后端服务，并自动处理不同操作系统的差异。

在**项目根目录**下运行：

```bash
python start.py
```

*   **Backend**: http://localhost:8000
*   **Frontend**: http://localhost:3000

---

## 🖥️ 使用指南

### 知识库管理 (Knowledge Base)
1.  点击右上角切换到 **"Knowledge Base"** 模式。
2.  点击 **"Upload"** 按钮上传 Markdown文件。
3.  上传后，列表会自动刷新。点击状态栏的 **"Processing"** 按钮，右侧会滑出 **Console**，展示后端 LangGraph 处理文件的实时日志。

### 智能问答 (Chat)
1.  切换回 **"Chat"** 模式。
2.  输入与上传文档相关的问题。
3.  观察 AI 的处理流程（Retrieving -> Thinking -> Generating）。
4.  查看答案下方的 **"Referenced sources"**，展开可查看引用的原文段落。

---

## 📸 截图预览
1.  **Chat 界面**: 展示对话、思维步骤和引用折叠。
<p align="center">
  <img src="resources/chat.png" width="80%" alt="chat"><br>
  <em>图3: Chat</em>
</p>

2.  **Knowledge 界面**: 展示文档列表和右侧黑色的 Console 日志窗口。
<p align="center">
  <img src="resources/kb.png" width="80%" alt="kb"><br>
  <em>图4: Knowledge Base</em>
</p>

