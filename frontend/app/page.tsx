"use client";

import React, { useState, useRef, useEffect } from 'react';
import { 
  Send, Sparkles, Database, Bot, User, Loader2, 
  Plus, FileText, CheckCircle2, AlertCircle, X, 
  Terminal, Search, ChevronRight, Clock, BookOpen, Brain, 
  MessageSquare, LayoutGrid, ChevronDown, Library
} from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import { v4 as uuidv4 } from 'uuid';

// --------------------------------------------------------------------------
// Types
// --------------------------------------------------------------------------

interface Step { node: string; timestamp: string; status: 'start' | 'complete'; }
interface Message {
  role: 'user' | 'assistant';
  content: string;
  steps: Step[];
  citations: any[]; // 引用数据
  isStreaming?: boolean;
  error?: string;
}

type DocStatus = 'uploading' | 'queued' | 'processing' | 'completed' | 'error';

interface IngestLog {
  timestamp: string;
  type: 'log' | 'progress' | 'done';
  message?: string;
  status?: string;
  node?: string;
}

interface DocumentItem {
  id: string;
  name: string;
  size: string;
  uploadDate: string;
  status: DocStatus;
  logs: IngestLog[];
  errorMessage?: string;
}

// --------------------------------------------------------------------------
// Main Application
// --------------------------------------------------------------------------

export default function App() {
  const [activeTab, setActiveTab] = useState<'chat' | 'knowledge'>('chat');
  const [documents, setDocuments] = useState<DocumentItem[]>([]);

  // -------------------------
  // 核心逻辑：上传与处理
  // -------------------------
  const formatSize = (bytes: number) => {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i];
  };

  const getTime = () => new Date().toLocaleTimeString('en-GB', { hour12: false });

  const updateDocStatus = (id: string, status: DocStatus) => {
      setDocuments(prev => prev.map(d => d.id === id ? { ...d, status } : d));
  };
  
  const addDocLog = (id: string, log: IngestLog) => {
      setDocuments(prev => prev.map(d => d.id === id ? { ...d, logs: [...d.logs, log] } : d));
  };

  const triggerIngestion = async (docId: string, filename: string) => {
    try {
        const response = await fetch('http://localhost:8000/ingest', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ filename: filename })
        });

        if (!response.body) throw new Error("No response body");
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (true) {
            const { value, done } = await reader.read();
            if (done) break;
            
            const chunk = decoder.decode(value, { stream: true });
            buffer += chunk;
            const lines = buffer.split('\n');
            buffer = lines.pop() || "";

            for (const line of lines) {
                if(!line.trim()) continue;
                try {
                    const data = JSON.parse(line);
                    addDocLog(docId, { 
                        timestamp: getTime(), 
                        type: data.type, 
                        message: data.message || data.content,
                        status: data.status,
                        node: data.node
                    });
                    
                    if (data.type === 'done' && data.status === 'success') {
                        updateDocStatus(docId, 'completed');
                    } else if (data.type === 'done' && data.status === 'error') {
                        updateDocStatus(docId, 'error');
                    }
                } catch(e) { console.error(e); }
            }
        }
    } catch (e) {
        updateDocStatus(docId, 'error');
        addDocLog(docId, { timestamp: getTime(), type: 'log', message: `Connection lost: ${e}` });
    }
  };

  const handleFileUpload = async (file: File) => {
    const newDocId = uuidv4 ? uuidv4() : Date.now().toString();
    
    const newDoc: DocumentItem = {
        id: newDocId,
        name: file.name,
        size: formatSize(file.size),
        uploadDate: new Date().toLocaleDateString(),
        status: 'uploading',
        logs: []
    };

    setDocuments(prev => [newDoc, ...prev]);

    const formData = new FormData();
    formData.append("file", file);

    try {
        const uploadRes = await fetch("http://localhost:8000/upload", {
            method: "POST",
            body: formData
        });
        
        if (!uploadRes.ok) throw new Error("Upload failed");
        
        updateDocStatus(newDocId, 'processing');
        addDocLog(newDocId, { timestamp: getTime(), type: 'log', message: 'Upload successful, starting ingestion pipeline...' });
        triggerIngestion(newDocId, file.name);

    } catch (error) {
        updateDocStatus(newDocId, 'error');
        addDocLog(newDocId, { timestamp: getTime(), type: 'log', message: `Error: ${error}` });
    }
  };


  return (
    <div className="flex flex-col h-screen bg-[#f3f4f6] text-gray-800 font-sans">
      
      {/* HEADER */}
      <header className="bg-white border-b border-gray-200 h-16 flex items-center justify-between px-6 shrink-0 z-10 shadow-sm">
          <div className="flex items-center">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-indigo-600 to-violet-600 flex items-center justify-center mr-3 shadow-md">
              <Sparkles className="text-white" size={18} />
            </div>
            <h1 className="text-lg font-bold text-gray-800 tracking-tight">Agent Pro</h1>
          </div>

          <div className="flex bg-gray-100/80 p-1 rounded-lg">
             <button 
                onClick={() => setActiveTab('chat')}
                className={`flex items-center px-4 py-1.5 rounded-md text-sm font-medium transition-all duration-200 ${activeTab === 'chat' ? 'bg-white text-indigo-600 shadow-sm' : 'text-gray-500 hover:text-gray-700'}`}
             >
                <MessageSquare size={16} className="mr-2"/>
                Chat
             </button>
             <button 
                onClick={() => setActiveTab('knowledge')}
                className={`flex items-center px-4 py-1.5 rounded-md text-sm font-medium transition-all duration-200 ${activeTab === 'knowledge' ? 'bg-white text-indigo-600 shadow-sm' : 'text-gray-500 hover:text-gray-700'}`}
             >
                <Database size={16} className="mr-2"/>
                Knowledge Base
                {documents.some(d => d.status === 'processing') && (
                    <span className="ml-2 w-2 h-2 rounded-full bg-blue-500 animate-pulse"></span>
                )}
             </button>
          </div>

          <div className="w-8 h-8 rounded-full bg-gray-200 flex items-center justify-center text-gray-500">
             <User size={16} />
          </div>
      </header>

      {/* Main Content Area */}
      <main className="flex-1 overflow-hidden relative">
          <div className={`h-full flex flex-col ${activeTab === 'chat' ? 'block' : 'hidden'}`}>
             <ChatView />
          </div>
          
          <div className={`h-full flex flex-col ${activeTab === 'knowledge' ? 'block' : 'hidden'}`}>
             <KnowledgeBaseView 
                documents={documents} 
                onUploadFile={handleFileUpload} 
             />
          </div>
      </main>
    </div>
  );
}

// --------------------------------------------------------------------------
// Sub-Component: Knowledge Base View (保持不变)
// --------------------------------------------------------------------------

interface KnowledgeBaseProps {
    documents: DocumentItem[];
    onUploadFile: (file: File) => void;
}

function KnowledgeBaseView({ documents, onUploadFile }: KnowledgeBaseProps) {
  const [isUploadModalOpen, setIsUploadModalOpen] = useState(false);
  const [viewingLogDocId, setViewingLogDocId] = useState<string | null>(null);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
        onUploadFile(e.target.files[0]);
        setIsUploadModalOpen(false);
    }
  };

  const activeLogDoc = documents.find(d => d.id === viewingLogDocId);

  return (
    <div className="flex flex-1 h-full bg-[#f8f9fc]">
        {/* Left Stats Panel */}
        <div className="w-64 bg-white border-r border-gray-200 p-6 flex flex-col hidden xl:flex">
            <h2 className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-6 flex items-center">
                <LayoutGrid size={12} className="mr-2"/> Library Overview
            </h2>
            
            <div className="space-y-2 mb-8">
                <div className="flex items-center justify-between text-sm text-gray-700 font-medium bg-gray-50 px-3 py-2.5 rounded-lg border border-gray-100">
                   <span>Total Documents</span>
                   <span className="bg-white text-gray-600 px-2 py-0.5 rounded text-xs border font-mono">{documents.length}</span>
                </div>
                <div className="flex items-center justify-between text-sm text-gray-500 px-3 py-2 rounded-lg">
                   <span>Processing</span>
                   <span className="text-indigo-600 font-bold font-mono">{documents.filter(d => d.status === 'processing').length}</span>
                </div>
            </div>
            
            <div className="mt-auto bg-gradient-to-br from-indigo-50 to-white p-4 rounded-xl border border-indigo-100">
                <h3 className="text-indigo-900 font-semibold text-sm mb-2">Storage Status</h3>
                <div className="w-full bg-indigo-100 h-1.5 rounded-full mb-2 overflow-hidden">
                    <div className="bg-indigo-500 h-full w-[15%]"></div>
                </div>
                <div className="text-[10px] text-indigo-400 flex justify-between">
                    <span>System Normal</span>
                    <span>15%</span>
                </div>
            </div>
        </div>

        {/* Right List Content */}
        <div className="flex-1 flex flex-col h-full overflow-hidden">
            {/* Toolbar */}
            <div className="h-16 bg-white border-b border-gray-200 flex items-center justify-between px-8 shrink-0">
                <div className="flex items-center space-x-4">
                     <h2 className="text-lg font-semibold text-gray-800">Document Management</h2>
                </div>
                <div className="flex items-center space-x-3">
                     <div className="relative hidden md:block">
                        <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" size={16}/>
                        <input placeholder="Search..." className="pl-9 pr-4 py-1.5 bg-gray-100 rounded-md text-sm border-none focus:ring-2 focus:ring-indigo-500/20 outline-none w-48 transition-all"/>
                     </div>
                     <button 
                        onClick={() => setIsUploadModalOpen(true)}
                        className="flex items-center bg-indigo-600 hover:bg-indigo-700 text-white px-4 py-2 rounded-lg text-sm font-medium transition-colors shadow-sm"
                     >
                        <Plus size={16} className="mr-2"/> Upload
                     </button>
                </div>
            </div>

            {/* Table */}
            <div className="flex-1 overflow-y-auto p-6 md:p-8">
                {documents.length === 0 ? (
                    <div className="flex flex-col items-center justify-center h-[60vh] text-gray-400 border-2 border-dashed border-gray-200 rounded-2xl bg-gray-50/50">
                        <div className="w-16 h-16 bg-white rounded-full flex items-center justify-center shadow-sm mb-4">
                             <FileText size={32} className="text-indigo-200"/>
                        </div>
                        <p className="text-gray-500 font-medium">Knowledge base is empty</p>
                        <button onClick={() => setIsUploadModalOpen(true)} className="mt-4 text-indigo-600 text-sm hover:underline">Upload your first document</button>
                    </div>
                ) : (
                    <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
                        <table className="w-full text-left text-sm">
                            <thead className="bg-gray-50 border-b border-gray-100 text-gray-500 font-medium">
                                <tr>
                                    <th className="px-6 py-4 font-normal">Document Name</th>
                                    <th className="px-6 py-4 font-normal w-32">Size</th>
                                    <th className="px-6 py-4 font-normal w-40">Date</th>
                                    <th className="px-6 py-4 font-normal w-40">Status</th>
                                </tr>
                            </thead>
                            <tbody className="divide-y divide-gray-50">
                                {documents.map((doc) => (
                                    <tr key={doc.id} className="hover:bg-gray-50/80 transition-colors group">
                                        <td className="px-6 py-4">
                                            <div className="flex items-center">
                                                <div className="w-8 h-8 rounded bg-indigo-50 text-indigo-600 flex items-center justify-center mr-3 shrink-0">
                                                    <FileText size={16}/>
                                                </div>
                                                <span className="font-medium text-gray-700 truncate max-w-[200px] md:max-w-md">{doc.name}</span>
                                            </div>
                                        </td>
                                        <td className="px-6 py-4 text-gray-500 font-mono text-xs">{doc.size}</td>
                                        <td className="px-6 py-4 text-gray-500">{doc.uploadDate}</td>
                                        <td className="px-6 py-4">
                                            <button 
                                                onClick={() => setViewingLogDocId(doc.id)}
                                                className={`flex items-center px-2.5 py-1 rounded-full text-xs font-medium border transition-all ${getStatusStyle(doc.status)}`}
                                            >
                                                {getStatusIcon(doc.status)}
                                                <span className="capitalize ml-1.5">{doc.status}</span>
                                                {(doc.status === 'processing' || doc.status === 'uploading') && <ChevronRight size={12} className="ml-1 opacity-50"/>}
                                            </button>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}
            </div>
        </div>

        {/* Console Drawer */}
        {activeLogDoc && (
            <div className="fixed inset-0 z-50 flex justify-end bg-black/10 backdrop-blur-[2px]" onClick={() => setViewingLogDocId(null)}>
                <div className="w-[600px] h-full bg-[#1e1e1e] shadow-2xl flex flex-col border-l border-gray-800 animate-in slide-in-from-right duration-300" onClick={(e) => e.stopPropagation()}>
                    <div className="h-14 border-b border-gray-800 flex items-center justify-between px-6 bg-[#252526]">
                        <div className="text-gray-200 font-mono text-sm flex items-center">
                            <Terminal size={14} className="mr-2 text-blue-400"/>
                            Console: <span className="text-gray-400 ml-2 truncate max-w-[200px]">{activeLogDoc.name}</span>
                        </div>
                        <button onClick={() => setViewingLogDocId(null)} className="text-gray-500 hover:text-white transition-colors">
                            <X size={18}/>
                        </button>
                    </div>
                    
                    <div className="flex-1 p-4 overflow-y-auto font-mono text-xs space-y-2 text-gray-300">
                        {activeLogDoc.logs.length === 0 ? (
                             <div className="text-gray-600 italic text-center mt-10">Initializing pipeline...</div>
                        ) : (
                            activeLogDoc.logs.map((log, i) => (
                                <div key={i} className="flex items-start leading-relaxed hover:bg-white/5 p-0.5 rounded transition-colors">
                                    <span className="text-zinc-500 mr-3 shrink-0 select-none w-16 text-right">{log.timestamp}</span>
                                    <div className="break-all flex-1">
                                        {log.type === 'progress' && (
                                            <span className={`mr-2 font-bold ${log.status === 'running' ? 'text-yellow-400' : 'text-green-400'}`}>
                                                {log.status === 'running' ? 'RUN' : 'OK'} &gt; [{log.node}]
                                            </span>
                                        )}
                                        <span className={`
                                            ${log.type === 'log' ? 'text-gray-300' : ''} 
                                            ${log.type === 'progress' ? 'text-gray-400' : ''} 
                                            ${log.type === 'done' && log.status === 'success' ? 'text-green-400 font-bold' : ''}
                                            ${log.type === 'done' && log.status === 'error' ? 'text-red-400 font-bold' : ''}
                                        `}>
                                            {log.message}
                                        </span>
                                    </div>
                                </div>
                            ))
                        )}
                        <div ref={(el) => { el?.scrollIntoView({ behavior: "smooth" }) }} />
                    </div>
                </div>
            </div>
        )}

        {/* Upload Modal */}
        {isUploadModalOpen && (
            <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm px-4">
                <div className="bg-white rounded-2xl shadow-xl w-full max-w-md p-6 animate-in zoom-in-95 duration-200">
                    <div className="flex justify-between items-center mb-6">
                        <h3 className="text-lg font-bold text-gray-800">Add New Document</h3>
                        <button onClick={() => setIsUploadModalOpen(false)}><X size={20} className="text-gray-400 hover:text-gray-600"/></button>
                    </div>
                    <label className="flex flex-col items-center justify-center w-full h-48 border-2 border-dashed border-indigo-200 rounded-xl bg-indigo-50/30 hover:bg-indigo-50 hover:border-indigo-400 transition-all cursor-pointer group">
                        <div className="flex flex-col items-center justify-center pt-5 pb-6">
                            <div className="w-12 h-12 bg-white rounded-full flex items-center justify-center shadow-sm mb-3 group-hover:scale-110 transition-transform">
                                <Plus className="text-indigo-600" size={24}/>
                            </div>
                            <p className="text-sm text-gray-700 font-medium">Click to upload Markdown/PDF</p>
                        </div>
                        <input type="file" className="hidden" accept=".md,.txt,.pdf" onChange={handleFileChange}/>
                    </label>
                </div>
            </div>
        )}
    </div>
  );
}

// --------------------------------------------------------------------------
// Chat View (修复布局宽度 + 恢复引用展开)
// --------------------------------------------------------------------------
function ChatView() {
    const [messages, setMessages] = useState<Message[]>([]);
    const [input, setInput] = useState("");
    const [isLoading, setIsLoading] = useState(false);
    const messagesEndRef = useRef<HTMLDivElement>(null);

    useEffect(() => {
        messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }, [messages, messages[messages.length - 1]?.content]);

    const handleSend = async () => {
        if (!input.trim() || isLoading) return;
        const userQuery = input;
        setInput("");
        setIsLoading(true);

        const newMessages: Message[] = [
          ...messages,
          { role: 'user', content: userQuery, steps: [], citations: [] },
          { role: 'assistant', content: '', steps: [], citations: [], isStreaming: true }
        ];
        setMessages(newMessages);

        try {
          const response = await fetch('http://localhost:8000/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ query: userQuery })
          });
          if (!response.body) throw new Error("No response body");
          const reader = response.body.getReader();
          const decoder = new TextDecoder();
          let buffer = "";

          while (true) {
            const { value, done } = await reader.read();
            if (done) break;
            const chunk = decoder.decode(value, { stream: true });
            buffer += chunk;
            const lines = buffer.split('\n');
            buffer = lines.pop() || ""; 

            for (const line of lines) {
              if (!line.trim()) continue;
              try {
                const data = JSON.parse(line);
                setMessages(prev => {
                  const updated = [...prev];
                  const lastMsg = { ...updated[updated.length - 1], steps: [...updated[updated.length - 1].steps] };
                  
                  if (data.type === 'status') {
                     const time = new Date().toLocaleTimeString('zh-CN', { hour12: false });
                     const idx = lastMsg.steps.findIndex(s => s.node === data.node);
                     if (data.status === 'start' && idx === -1) {
                        lastMsg.steps.push({ node: data.node, timestamp: time, status: 'start' });
                     } else if (data.status === 'complete' && idx !== -1) {
                        lastMsg.steps[idx] = { ...lastMsg.steps[idx], status: 'complete', timestamp: time };
                     } else if (data.status === 'complete' && idx === -1) {
                         lastMsg.steps.push({ node: data.node, timestamp: time, status: 'complete' });
                     }
                  } 
                  else if (data.type === 'citations') lastMsg.citations = data.data;
                  else if (data.type === 'answer') lastMsg.content += data.content;

                  updated[updated.length - 1] = lastMsg;
                  return updated;
                });
              } catch (e) { console.error(e); }
            }
          }
        } catch (error) {
           console.error(error);
        } finally {
          setIsLoading(false);
          setMessages(prev => {
             const updated = [...prev];
             if(updated.length > 0) updated[updated.length-1].isStreaming = false;
             return updated;
          });
        }
    };

    const getNodeInfo = (nodeName: string) => {
        const map: Record<string, {label: string, icon: React.ReactNode}> = {
          'retrieve': { label: 'Knowledge Retrieve', icon: <Search size={14} /> },
          'plan_and_decide': { label: 'Thinking', icon: <Brain size={14} /> },
          'execute_tools': { label: 'Deep Exploration', icon: <BookOpen size={14} /> },
          'generate': { label: 'Generating', icon: <CheckCircle2 size={14} /> }
        };
        return map[nodeName] || { label: nodeName, icon: <Loader2 size={14} /> };
    };

    return (
        <div className="flex flex-col h-full bg-[#f8f9fc]">
             <div className="flex-1 overflow-y-auto p-4 md:p-6 space-y-6">
                
                {/* 1. 约束内容宽度，使其居中显示 (max-w-4xl mx-auto) */}
                <div className="max-w-4xl mx-auto space-y-6">
                    {messages.length === 0 && (
                         <div className="h-[60vh] flex flex-col items-center justify-center text-gray-400 animate-in fade-in duration-700">
                            <div className="w-16 h-16 bg-white rounded-2xl shadow-sm border border-gray-100 flex items-center justify-center mb-6">
                                <Bot size={32} className="text-indigo-500"/>
                            </div>
                            <h2 className="text-xl font-semibold text-gray-700 mb-2">How can I help you today?</h2>
                            <p className="text-sm font-medium text-gray-400">Ask me anything about your documents</p>
                         </div>
                    )}

                    {messages.map((msg, idx) => (
                        <div key={idx} className={`flex gap-4 ${msg.role === 'user' ? 'flex-row-reverse' : ''} animate-in fade-in slide-in-from-bottom-2 duration-300`}>
                             <div className={`w-9 h-9 rounded-full flex items-center justify-center shrink-0 border ${msg.role === 'user' ? 'bg-indigo-600 text-white border-indigo-600' : 'bg-white text-indigo-600 border-gray-200'}`}>
                                {msg.role === 'user' ? <User size={18} /> : <Bot size={18} />}
                             </div>
                             <div className={`max-w-[90%] px-5 py-4 rounded-2xl shadow-sm border ${msg.role === 'user' ? 'bg-indigo-600 text-white border-indigo-600 rounded-tr-none' : 'bg-white border-gray-200 rounded-tl-none'}`}>
                                
                                {/* 思考步骤 */}
                                {msg.role === 'assistant' && msg.steps.length > 0 && (
                                    <div className="mb-4 bg-gray-50/80 rounded border border-gray-100 p-2.5 space-y-1.5 min-w-[300px]">
                                        {msg.steps.map((step, sIdx) => (
                                            <div key={sIdx} className={`text-xs flex items-center font-medium ${step.status === 'start' ? 'text-indigo-600' : 'text-gray-400'}`}>
                                                {step.status === 'start' ? <Loader2 size={12} className="animate-spin mr-2"/> : getNodeInfo(step.node).icon} 
                                                <span className="ml-1.5">{getNodeInfo(step.node).label}</span>
                                            </div>
                                        ))}
                                    </div>
                                )}
                                
                                {/* 消息内容 */}
                                <div className={`prose prose-sm max-w-none ${msg.role === 'user' ? 'prose-invert' : 'prose-slate'}`}>
                                    <ReactMarkdown>{msg.content}</ReactMarkdown>
                                    {msg.isStreaming && !msg.content && <span className="animate-pulse">...</span>}
                                </div>

                                {/* 2. 引用展示 (恢复了可展开的 Details/Summary 结构) */}
                                {msg.citations.length > 0 && !msg.isStreaming && (
                                    <div className="mt-4 pt-3 border-t border-gray-100/20 animate-in fade-in slide-in-from-top-2 duration-500">
                                        <details className="group">
                                            <summary className="list-none flex cursor-pointer items-center text-xs font-medium text-gray-500 hover:text-indigo-600 transition-colors select-none w-fit">
                                                <Library size={12} className="mr-1.5"/> 
                                                Referenced {msg.citations.length} sources
                                                <ChevronDown size={12} className="ml-1 transition-transform group-open:rotate-180" />
                                            </summary>
                                            
                                            <div className="mt-3 grid gap-2">
                                                {msg.citations.map((ref, rIdx) => {
                                                    // 解析引用内容的逻辑 (兼容字符串和对象)
                                                    let title = `document #${rIdx + 1}`;
                                                    let content = "";
                                                    
                                                    if (typeof ref === 'string') {
                                                        let cleanRef = ref.replace(/^(\*\*Snippet Content\*\*[:：]?|\*\*Content\*\*[:：]?)\s*/i, '');
                                                        const titleMatch = cleanRef.match(/(?:Knowledge Title|Title)[:：]\s*(.*?)(?:\n|\s{2,}|$)/);
                                                        if (titleMatch && titleMatch[1]) {
                                                            title = titleMatch[1].trim();
                                                        } else {
                                                            const firstLine = cleanRef.split('\n')[0];
                                                            if (firstLine.length < 50 && firstLine.trim().length > 0) {
                                                                title = firstLine.replace(/^#+\s*/, '').trim();
                                                            }
                                                        }
                                                        content = cleanRef
                                                            .replace(/(?:Knowledge Title|Title)[:：].*?(\n|\s{2,}|$)/g, '') 
                                                            .replace(/(?:Full Heading Path|Path)[:：].*?(\n|\s{2,}|$)/g, '') 
                                                            .replace(/(?:Original Content|Content)[:：]\s*/g, '')
                                                            .trim();
                                                    } else {
                                                        title = ref.title || title;
                                                        content = ref.full_content || ref.content || "Currently Empty";
                                                    }

                                                    return (
                                                        <CitationCard 
                                                            key={rIdx} 
                                                            index={rIdx + 1} 
                                                            title={title.replace(/\*\*/g, '')} 
                                                            content={content} 
                                                        />
                                                    );
                                                })}
                                            </div>
                                        </details>
                                    </div>
                                )}
                             </div>
                        </div>
                    ))}
                </div>
                <div ref={messagesEndRef}/>
             </div>

             {/* 底部输入框区域 (同样加了 max-w-4xl mx-auto) */}
             <div className="p-4 md:p-6 bg-white border-t border-gray-200">
                <div className="max-w-4xl mx-auto">
                    <div className="relative flex items-end bg-gray-50 border border-gray-200 rounded-xl focus-within:ring-2 focus-within:ring-indigo-500/20 focus-within:border-indigo-500 transition-all shadow-sm">
                        <textarea 
                            className="w-full bg-transparent border-none rounded-xl py-3.5 px-4 outline-none resize-none max-h-32 min-h-[50px]"
                            placeholder="Type your message..."
                            rows={1}
                            value={input}
                            onChange={e => setInput(e.target.value)}
                            onKeyDown={e => {
                                if (e.key === 'Enter' && !e.shiftKey) {
                                    e.preventDefault();
                                    handleSend();
                                }
                            }}
                        />
                        <div className="pb-2 pr-2">
                            <button 
                                onClick={handleSend} 
                                disabled={isLoading || !input.trim()}
                                className={`p-2 rounded-lg transition-all ${isLoading || !input.trim() ? 'bg-gray-200 text-gray-400' : 'bg-indigo-600 text-white hover:bg-indigo-700 shadow-md'}`}
                            >
                                {isLoading ? <Loader2 className="animate-spin" size={18}/> : <Send size={18}/>}
                            </button>
                        </div>
                    </div>
                    <p className="text-center text-xs text-gray-400 mt-2">AI can make mistakes. Please check important information.</p>
                </div>
             </div>
        </div>
    )
}

// --------------------------------------------------------------------------
// Helper Component: Citation Card (恢复了这个组件用于展示详情)
// --------------------------------------------------------------------------
function CitationCard({ index, title, content }: { index: number, title: string, content: string }) {
  const [isExpanded, setIsExpanded] = useState(false);

  return (
    <div className="text-xs text-gray-600 bg-gray-50 border border-gray-100 p-3 rounded-lg hover:bg-indigo-50/30 hover:border-indigo-100 transition-all">
      <div className="font-semibold text-gray-800 mb-2 flex items-start">
        <span className="bg-indigo-100 text-indigo-700 text-[10px] px-1.5 rounded mr-2 mt-0.5 shrink-0 select-none">
          {index}
        </span>
        <span className="line-clamp-1" title={title}>
          {title}
        </span>
      </div>

      <div className="pl-6">
        <div 
          className={`prose prose-xs max-w-none prose-p:my-0 prose-ul:my-0 prose-li:my-0 text-gray-600 overflow-hidden transition-all duration-300 ${isExpanded ? '' : 'line-clamp-2 max-h-[3em]'}`}
        >
          <ReactMarkdown>{content}</ReactMarkdown>
        </div>

        <button 
          onClick={(e) => {
            e.preventDefault();
            setIsExpanded(!isExpanded);
          }}
          className="mt-2 flex items-center text-[10px] text-indigo-600 hover:text-indigo-800 font-medium transition-colors focus:outline-none select-none cursor-pointer"
        >
          {isExpanded ? (
            <>
              Collapse Content <ChevronDown size={10} className="ml-1 rotate-180 transition-transform" />
            </>
          ) : (
            <>
              View All <ChevronDown size={10} className="ml-1 transition-transform" />
            </>
          )}
        </button>
      </div>
    </div>
  );
}

// --------------------------------------------------------------------------
// Other Helpers
// --------------------------------------------------------------------------

function getStatusStyle(status: DocStatus) {
    switch (status) {
        case 'completed': return 'bg-green-50 border-green-200 text-green-700 hover:bg-green-100 cursor-default';
        case 'processing': return 'bg-blue-50 border-blue-200 text-blue-700 hover:bg-blue-100 cursor-pointer shadow-sm';
        case 'uploading': return 'bg-yellow-50 border-yellow-200 text-yellow-700 cursor-wait';
        case 'error': return 'bg-red-50 border-red-200 text-red-700 hover:bg-red-100 cursor-pointer';
        default: return 'bg-gray-100 text-gray-600';
    }
}

function getStatusIcon(status: DocStatus) {
    switch (status) {
        case 'completed': return <CheckCircle2 size={14} />;
        case 'processing': return <Loader2 size={14} className="animate-spin" />;
        case 'uploading': return <Loader2 size={14} className="animate-spin" />;
        case 'error': return <AlertCircle size={14} />;
        default: return <Clock size={14} />;
    }
}