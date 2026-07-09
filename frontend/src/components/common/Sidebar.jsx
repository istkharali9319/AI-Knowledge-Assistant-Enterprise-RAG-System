import { NavLink } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";

const NAV_ITEMS = [
  { to: "/dashboard", icon: "bi-grid", label: "Dashboard" },
  { to: "/documents", icon: "bi-files", label: "Documents" },
  { to: "/chat", icon: "bi-chat-dots", label: "Chat" },
];

export default function Sidebar() {
  const { user } = useAuth();

  return (
    <nav
      className="d-flex flex-column bg-dark text-white p-3 gap-1"
      style={{ width: 220, minWidth: 220 }}
    >
      <div className="fw-bold fs-5 mb-3 d-flex align-items-center gap-2">
        <i className="bi bi-robot text-primary" />
        RAG AI
      </div>

      {NAV_ITEMS.map(({ to, icon, label }) => (
        <NavLink
          key={to}
          to={to}
          className={({ isActive }) =>
            `nav-link d-flex align-items-center gap-2 rounded px-3 py-2 text-white ${
              isActive ? "bg-primary" : "hover-bg"
            }`
          }
        >
          <i className={`bi ${icon}`} />
          {label}
        </NavLink>
      ))}

      {user?.role === "admin" && (
        <NavLink
          to="/admin"
          className={({ isActive }) =>
            `nav-link d-flex align-items-center gap-2 rounded px-3 py-2 text-white mt-2 ${
              isActive ? "bg-warning text-dark" : ""
            }`
          }
        >
          <i className="bi bi-shield-lock" />
          Admin
        </NavLink>
      )}
    </nav>
  );
}
