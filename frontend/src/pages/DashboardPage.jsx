import { useQuery } from "@tanstack/react-query";
import api from "../api/axiosInstance";
import { useAuth } from "../context/AuthContext";
import { Link } from "react-router-dom";

function StatCard({ icon, label, value, color }) {
  return (
    <div className="card border-0 shadow-sm h-100">
      <div className="card-body d-flex align-items-center gap-3">
        <div className={`rounded-circle p-3 bg-${color} bg-opacity-10`}>
          <i className={`bi ${icon} fs-4 text-${color}`} />
        </div>
        <div>
          <div className="text-muted small">{label}</div>
          <div className="fw-bold fs-4">{value ?? "—"}</div>
        </div>
      </div>
    </div>
  );
}

export default function DashboardPage() {
  const { user } = useAuth();
  const { data } = useQuery({
    queryKey: ["analytics"],
    queryFn: () => api.get("/analytics").then((r) => r.data),
    enabled: user?.role === "admin",
    retry: false,
  });

  const stats = data?.stats;

  return (
    <div>
      <h4 className="fw-bold mb-1">Welcome back, {user?.full_name || user?.username} 👋</h4>
      <p className="text-muted mb-4">Here's what's happening in your workspace.</p>

      {stats && (
        <div className="row g-3 mb-4">
          <div className="col-md-3">
            <StatCard icon="bi-people" label="Total Users" value={stats.total_users} color="primary" />
          </div>
          <div className="col-md-3">
            <StatCard icon="bi-files" label="Documents" value={stats.total_documents} color="success" />
          </div>
          <div className="col-md-3">
            <StatCard icon="bi-chat-dots" label="Chats" value={stats.total_chats} color="info" />
          </div>
          <div className="col-md-3">
            <StatCard icon="bi-stars" label="Avg Rating" value={stats.avg_rating?.toFixed(1)} color="warning" />
          </div>
        </div>
      )}

      <div className="row g-3">
        <div className="col-md-6">
          <div className="card border-0 shadow-sm">
            <div className="card-body">
              <h6 className="fw-bold mb-3"><i className="bi bi-lightning me-2 text-primary" />Quick Actions</h6>
              <div className="d-grid gap-2">
                <Link to="/documents" className="btn btn-outline-primary">
                  <i className="bi bi-upload me-2" />Upload Document
                </Link>
                <Link to="/chat" className="btn btn-primary">
                  <i className="bi bi-chat me-2" />Start New Chat
                </Link>
              </div>
            </div>
          </div>
        </div>
        <div className="col-md-6">
          <div className="card border-0 shadow-sm h-100">
            <div className="card-body">
              <h6 className="fw-bold mb-3"><i className="bi bi-info-circle me-2 text-info" />About This System</h6>
              <ul className="list-unstyled text-muted small mb-0">
                <li><i className="bi bi-check2 text-success me-2" />RAG-powered answers from your documents</li>
                <li><i className="bi bi-check2 text-success me-2" />Streaming responses with citations</li>
                <li><i className="bi bi-check2 text-success me-2" />Multi-document search with reranking</li>
                <li><i className="bi bi-check2 text-success me-2" />Conversation memory across sessions</li>
              </ul>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
