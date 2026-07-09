import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import api from "../api/axiosInstance";
import { useAuth } from "../context/AuthContext";
import { Navigate } from "react-router-dom";
import toast from "react-hot-toast";

export default function AdminPage() {
  const { user } = useAuth();
  const qc = useQueryClient();

  if (user?.role !== "admin") return <Navigate to="/dashboard" replace />;

  const { data: analytics } = useQuery({
    queryKey: ["analytics"],
    queryFn: () => api.get("/analytics").then((r) => r.data),
  });

  const { data: users } = useQuery({
    queryKey: ["admin-users"],
    queryFn: () => api.get("/admin/users").then((r) => r.data),
  });

  const toggleMut = useMutation({
    mutationFn: (id) => api.patch(`/admin/users/${id}/toggle-status`),
    onSuccess: () => {
      qc.invalidateQueries(["admin-users"]);
      toast.success("User status updated");
    },
  });

  const stats = analytics?.stats;

  return (
    <div>
      <h4 className="fw-bold mb-4"><i className="bi bi-shield-lock me-2" />Admin Panel</h4>

      {stats && (
        <div className="row g-3 mb-4">
          {[
            ["Users", stats.total_users, "people", "primary"],
            ["Documents", stats.total_documents, "files", "success"],
            ["Messages", stats.total_messages, "chat-dots", "info"],
            ["Tokens Used", stats.total_tokens_used?.toLocaleString(), "lightning", "warning"],
            ["Avg Rating", stats.avg_rating?.toFixed(2), "stars", "danger"],
            ["Avg Latency", `${analytics.avg_latency_ms?.toFixed(0)}ms`, "clock", "secondary"],
          ].map(([label, val, icon, color]) => (
            <div key={label} className="col-md-2">
              <div className="card border-0 shadow-sm text-center p-3">
                <i className={`bi bi-${icon} fs-4 text-${color} mb-1`} />
                <div className="fw-bold">{val}</div>
                <div className="text-muted small">{label}</div>
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="card border-0 shadow-sm">
        <div className="card-body p-0">
          <div className="p-3 border-bottom fw-semibold">User Management</div>
          <table className="table table-hover mb-0">
            <thead className="table-light">
              <tr>
                <th>Username</th>
                <th>Email</th>
                <th>Role</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {users?.map((u) => (
                <tr key={u.id}>
                  <td className="fw-medium">{u.username}</td>
                  <td className="text-muted">{u.email}</td>
                  <td>
                    <span className={`badge ${u.role === "admin" ? "bg-warning text-dark" : "bg-secondary"}`}>
                      {u.role || "user"}
                    </span>
                  </td>
                  <td>
                    <span className={`badge ${u.is_active ? "bg-success" : "bg-danger"}`}>
                      {u.is_active ? "Active" : "Disabled"}
                    </span>
                  </td>
                  <td>
                    <button
                      className={`btn btn-sm ${u.is_active ? "btn-outline-danger" : "btn-outline-success"}`}
                      onClick={() => toggleMut.mutate(u.id)}
                    >
                      {u.is_active ? "Disable" : "Enable"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
