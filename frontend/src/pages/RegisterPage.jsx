import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import toast from "react-hot-toast";

export default function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ email: "", username: "", password: "", full_name: "" });
  const [loading, setLoading] = useState(false);

  const handle = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      await register(form);
      toast.success("Account created! Please sign in.");
      navigate("/login");
    } catch (err) {
      toast.error(err.response?.data?.detail || "Registration failed");
    } finally {
      setLoading(false);
    }
  };

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  return (
    <div className="d-flex vh-100 align-items-center justify-content-center bg-light">
      <div className="card shadow-sm" style={{ width: 440 }}>
        <div className="card-body p-5">
          <div className="text-center mb-4">
            <i className="bi bi-robot display-4 text-primary" />
            <h4 className="mt-2 fw-bold">Create Account</h4>
          </div>
          <form onSubmit={handle}>
            <div className="mb-3">
              <label className="form-label">Full Name</label>
              <input className="form-control" value={form.full_name} onChange={set("full_name")} />
            </div>
            <div className="mb-3">
              <label className="form-label">Username</label>
              <input className="form-control" value={form.username} onChange={set("username")} required minLength={3} />
            </div>
            <div className="mb-3">
              <label className="form-label">Email</label>
              <input type="email" className="form-control" value={form.email} onChange={set("email")} required />
            </div>
            <div className="mb-4">
              <label className="form-label">Password</label>
              <input type="password" className="form-control" value={form.password} onChange={set("password")} required minLength={8} />
              <small className="text-muted">Min 8 chars, 1 uppercase, 1 digit</small>
            </div>
            <button className="btn btn-primary w-100" disabled={loading}>
              {loading ? <span className="spinner-border spinner-border-sm me-2" /> : null}
              Create Account
            </button>
          </form>
          <p className="text-center mt-3 text-muted small">
            Already have an account?{" "}
            <Link to="/login" className="text-primary">Sign in</Link>
          </p>
        </div>
      </div>
    </div>
  );
}
