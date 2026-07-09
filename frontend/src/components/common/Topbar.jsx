import { useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import toast from "react-hot-toast";

export default function Topbar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    toast.success("Logged out");
    navigate("/login");
  };

  return (
    <header className="border-bottom bg-white px-4 py-2 d-flex align-items-center justify-content-end gap-3">
      <span className="text-muted small">
        <i className="bi bi-person-circle me-1" />
        {user?.username}
      </span>
      <span className={`badge ${user?.role === "admin" ? "bg-warning text-dark" : "bg-secondary"}`}>
        {user?.role}
      </span>
      <button className="btn btn-sm btn-outline-danger" onClick={handleLogout}>
        <i className="bi bi-box-arrow-right me-1" />
        Logout
      </button>
    </header>
  );
}
