import { useState, useRef, useEffect } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import api from "../api/axiosInstance";
import { useAuth } from "../context/AuthContext";
import toast from "react-hot-toast";

function SourceBadge({ source }) {
  return (
    <span
      className="badge bg-light text-dark border me-1 mb-1"
      title={source.chunk_text}
      style={{ cursor: "help", maxWidth: 200, overflow: "hidden", textOverflow: "ellipsis" }}
    >
      <i className="bi bi-file-earmark-text me-1" />
      {source.document_title} {source.page ? `p.${source.page}` : ""}
    </span>
  );
}

function MessageBubble({ msg }) {
  const isUser = msg.role === "user";
  return (
    <div className={`d-flex mb-3 ${isUser ? "justify-content-end" : "justify-content-start"}`}>
      <div style={{ maxWidth: "80%" }}>
        <div
          className={`rounded-3 px-3 py-2 ${
            isUser ? "bg-primary text-white" : "bg-white border shadow-sm"
          }`}
        >
          {isUser ? (
            <span>{msg.content}</span>
          ) : (
            <div className="markdown-body">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{msg.content}</ReactMarkdown>
            </div>
          )}
        </div>
        {msg.sources?.length > 0 && (
          <div className="mt-1">
            <small className="text-muted me-1">Sources:</small>
            {msg.sources.map((s, i) => <SourceBadge key={i} source={s} />)}
          </div>
        )}
      </div>
    </div>
  );
}

const CONTENT_TYPE_OPTIONS = [
  { value: "text", label: "Text" },
  { value: "image", label: "Images" },
  { value: "table", label: "Tables" },
];

const FILE_TYPE_OPTIONS = ["pdf", "docx", "txt", "md", "html"];

function buildFiltersPayload(filters) {
  const payload = {};
  if (filters.contentTypes.length > 0) payload.content_types = filters.contentTypes;
  if (filters.fileTypes.length > 0) payload.file_types = filters.fileTypes;
  if (filters.dateFrom) payload.date_from = filters.dateFrom;
  if (filters.dateTo) payload.date_to = filters.dateTo;
  return Object.keys(payload).length > 0 ? payload : undefined;
}

function toggleValue(list, value) {
  return list.includes(value) ? list.filter((v) => v !== value) : [...list, value];
}

function FilterPanel({ filters, setFilters }) {
  const [open, setOpen] = useState(false);
  const activeCount =
    filters.contentTypes.length + filters.fileTypes.length + (filters.dateFrom ? 1 : 0) + (filters.dateTo ? 1 : 0);

  return (
    <div className="border-bottom">
      <button
        className="btn btn-sm w-100 text-start d-flex justify-content-between align-items-center px-3 py-2 rounded-0"
        onClick={() => setOpen((o) => !o)}
      >
        <span>
          <i className="bi bi-funnel me-1" />
          Filters {activeCount > 0 && <span className="badge bg-primary ms-1">{activeCount}</span>}
        </span>
        <i className={`bi bi-chevron-${open ? "up" : "down"}`} />
      </button>
      {open && (
        <div className="px-3 pb-3">
          <div className="small fw-semibold text-muted mb-1">Content type</div>
          {CONTENT_TYPE_OPTIONS.map((opt) => (
            <div className="form-check form-check-sm" key={opt.value}>
              <input
                className="form-check-input"
                type="checkbox"
                id={`ct-${opt.value}`}
                checked={filters.contentTypes.includes(opt.value)}
                onChange={() =>
                  setFilters((f) => ({ ...f, contentTypes: toggleValue(f.contentTypes, opt.value) }))
                }
              />
              <label className="form-check-label small" htmlFor={`ct-${opt.value}`}>
                {opt.label}
              </label>
            </div>
          ))}

          <div className="small fw-semibold text-muted mb-1 mt-2">File type</div>
          {FILE_TYPE_OPTIONS.map((ft) => (
            <div className="form-check form-check-sm" key={ft}>
              <input
                className="form-check-input"
                type="checkbox"
                id={`ft-${ft}`}
                checked={filters.fileTypes.includes(ft)}
                onChange={() => setFilters((f) => ({ ...f, fileTypes: toggleValue(f.fileTypes, ft) }))}
              />
              <label className="form-check-label small" htmlFor={`ft-${ft}`}>
                {ft}
              </label>
            </div>
          ))}

          <div className="small fw-semibold text-muted mb-1 mt-2">Date range</div>
          <input
            type="date"
            className="form-control form-control-sm mb-1"
            value={filters.dateFrom}
            onChange={(e) => setFilters((f) => ({ ...f, dateFrom: e.target.value }))}
          />
          <input
            type="date"
            className="form-control form-control-sm"
            value={filters.dateTo}
            onChange={(e) => setFilters((f) => ({ ...f, dateTo: e.target.value }))}
          />

          {activeCount > 0 && (
            <button
              className="btn btn-sm btn-link text-decoration-none px-0 mt-2"
              onClick={() => setFilters({ contentTypes: [], fileTypes: [], dateFrom: "", dateTo: "" })}
            >
              Clear filters
            </button>
          )}
        </div>
      )}
    </div>
  );
}

export default function ChatPage() {
  const { chatId } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const bottomRef = useRef();
  const [input, setInput] = useState("");
  const [messages, setMessages] = useState([]);
  const [streaming, setStreaming] = useState(false);
  const [streamingContent, setStreamingContent] = useState("");
  const [currentChatId, setCurrentChatId] = useState(chatId || null);
  const [filters, setFilters] = useState({ contentTypes: [], fileTypes: [], dateFrom: "", dateTo: "" });

  const { data: chatHistory } = useQuery({
    queryKey: ["chats"],
    queryFn: () => api.get("/chat/history").then((r) => r.data),
  });

  const { data: chatDetail } = useQuery({
    queryKey: ["chat", currentChatId],
    queryFn: () => api.get(`/chat/${currentChatId}`).then((r) => r.data),
    enabled: !!currentChatId && !streaming,
  });

  useEffect(() => {
    if (chatDetail?.messages) setMessages(chatDetail.messages);
  }, [chatDetail]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streamingContent]);

  const sendMessage = async () => {
    if (!input.trim() || streaming) return;
    const question = input.trim();
    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: question, id: Date.now() }]);
    setStreaming(true);
    setStreamingContent("");

    try {
      const response = await fetch("/api/v1/chat", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${localStorage.getItem("access_token")}`,
        },
        body: JSON.stringify({
          message: question,
          chat_id: currentChatId,
          stream: true,
          filters: buildFiltersPayload(filters),
        }),
      });

      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail || body.message || `Request failed (${response.status})`);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let fullContent = "";
      let sources = [];
      let newChatId = currentChatId;
      // SSE lines can be split across separate network chunks, so partial
      // lines must be buffered and only complete ones parsed — otherwise a
      // line split mid-JSON throws, gets silently swallowed below, and that
      // event (often the final "done" event) is lost.
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() ?? "";
        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          try {
            const data = JSON.parse(line.slice(6));
            if (data.type === "chat_id") {
              newChatId = data.chat_id;
              setCurrentChatId(newChatId);
              navigate(`/chat/${newChatId}`, { replace: true });
            } else if (data.type === "sources") {
              sources = data.sources;
            } else if (data.type === "token") {
              fullContent += data.content;
              setStreamingContent(fullContent);
            } else if (data.type === "done") {
              setMessages((prev) => [
                ...prev,
                { role: "assistant", content: fullContent, sources, id: data.message_id },
              ]);
              setStreamingContent("");
              qc.invalidateQueries({ queryKey: ["chats"] });
            }
          } catch {}
        }
      }
    } catch (err) {
      toast.error(err.message || "Failed to get response");
    } finally {
      setStreaming(false);
    }
  };

  return (
    <div className="d-flex h-100 gap-3">
      {/* Sidebar: chat history */}
      <div className="bg-white border rounded-3 d-flex flex-column" style={{ width: 240, minWidth: 240 }}>
        <div className="p-3 border-bottom d-flex justify-content-between align-items-center">
          <span className="fw-semibold small">Chats</span>
          <button
            className="btn btn-sm btn-primary"
            onClick={() => { setCurrentChatId(null); setMessages([]); navigate("/chat"); }}
          >
            <i className="bi bi-plus" />
          </button>
        </div>
        <FilterPanel filters={filters} setFilters={setFilters} />
        <div className="overflow-auto flex-grow-1">
          {chatHistory?.items?.map((chat) => (
            <button
              key={chat.id}
              className={`btn btn-sm w-100 text-start rounded-0 border-0 border-bottom px-3 py-2 ${
                currentChatId === chat.id ? "bg-primary text-white" : "text-dark"
              }`}
              onClick={() => {
                setCurrentChatId(chat.id);
                navigate(`/chat/${chat.id}`);
              }}
            >
              <div className="text-truncate small">{chat.title}</div>
              <div className={`very-small ${currentChatId === chat.id ? "text-white-50" : "text-muted"}`}>
                {new Date(chat.updated_at).toLocaleDateString()}
              </div>
            </button>
          ))}
        </div>
      </div>

      {/* Main chat area */}
      <div className="d-flex flex-column flex-grow-1 bg-white border rounded-3 overflow-hidden">
        <div className="flex-grow-1 overflow-auto p-4">
          {messages.length === 0 && !streamingContent && (
            <div className="text-center text-muted mt-5">
              <i className="bi bi-robot display-3 d-block mb-3 text-primary" />
              <h5>Ask anything about your documents</h5>
              <p className="small">Upload documents first, then ask questions here.</p>
            </div>
          )}
          {messages.map((msg, i) => <MessageBubble key={msg.id || i} msg={msg} />)}
          {streamingContent && (
            <MessageBubble
              msg={{ role: "assistant", content: streamingContent + "▌", sources: [] }}
            />
          )}
          <div ref={bottomRef} />
        </div>

        {/* Input */}
        <div className="border-top p-3">
          <div className="input-group">
            <textarea
              className="form-control"
              rows={2}
              placeholder="Ask a question about your documents…"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  sendMessage();
                }
              }}
              disabled={streaming}
              style={{ resize: "none" }}
            />
            <button
              className="btn btn-primary"
              onClick={sendMessage}
              disabled={streaming || !input.trim()}
            >
              {streaming ? (
                <span className="spinner-border spinner-border-sm" />
              ) : (
                <i className="bi bi-send" />
              )}
            </button>
          </div>
          <small className="text-muted mt-1 d-block">Enter to send, Shift+Enter for new line</small>
        </div>
      </div>
    </div>
  );
}
