import { useState, useRef } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import api from "../api/axiosInstance";
import toast from "react-hot-toast";

const STATUS_BADGE = {
  indexed: "success",
  processing: "warning",
  pending: "secondary",
  failed: "danger",
};

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export default function DocumentsPage() {
  const qc = useQueryClient();
  const fileRef = useRef();
  const [uploading, setUploading] = useState(false);
  const [url, setUrl] = useState("");
  const [urlTitle, setUrlTitle] = useState("");
  const [ingestingUrl, setIngestingUrl] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ["documents"],
    queryFn: () => api.get("/documents").then((r) => r.data),
    refetchInterval: 5000,
  });

  const deleteMut = useMutation({
    mutationFn: (id) => api.delete(`/documents/${id}`),
    onSuccess: () => {
      qc.invalidateQueries(["documents"]);
      toast.success("Document deleted");
    },
    onError: () => toast.error("Delete failed"),
  });

  const handleUpload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    setUploading(true);
    try {
      await api.post("/documents/upload", form, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      qc.invalidateQueries(["documents"]);
      toast.success("Document uploaded and indexing started");
    } catch (err) {
      toast.error(err.response?.data?.detail || "Upload failed");
    } finally {
      setUploading(false);
      fileRef.current.value = "";
    }
  };

  const handleIngestUrl = async (e) => {
    e.preventDefault();
    if (!url) return;
    setIngestingUrl(true);
    try {
      await api.post("/documents/ingest-url", { url, title: urlTitle || undefined });
      qc.invalidateQueries(["documents"]);
      toast.success("URL ingestion started");
      setUrl("");
      setUrlTitle("");
    } catch (err) {
      toast.error(err.response?.data?.detail || "URL ingestion failed");
    } finally {
      setIngestingUrl(false);
    }
  };

  return (
    <div>
      <h4 className="fw-bold mb-4">Documents</h4>

      <div className="row g-3 mb-4">
        <div className="col-md-6">
          <div className="card border-0 shadow-sm">
            <div className="card-body">
              <h6 className="fw-semibold mb-3"><i className="bi bi-upload me-2" />Upload File</h6>
              <p className="text-muted small">Supported: PDF, DOCX, TXT, MD, HTML (max 50 MB)</p>
              <input
                ref={fileRef}
                type="file"
                className="form-control"
                accept=".pdf,.docx,.txt,.md,.html"
                onChange={handleUpload}
                disabled={uploading}
              />
              {uploading && (
                <div className="mt-2 d-flex align-items-center gap-2 text-primary small">
                  <span className="spinner-border spinner-border-sm" />
                  Uploading and indexing…
                </div>
              )}
            </div>
          </div>
        </div>
        <div className="col-md-6">
          <div className="card border-0 shadow-sm">
            <div className="card-body">
              <h6 className="fw-semibold mb-3"><i className="bi bi-link-45deg me-2" />Ingest URL</h6>
              <form onSubmit={handleIngestUrl}>
                <input
                  className="form-control mb-2"
                  placeholder="https://... or YouTube URL"
                  value={url}
                  onChange={(e) => setUrl(e.target.value)}
                  required
                />
                <input
                  className="form-control mb-2"
                  placeholder="Title (optional)"
                  value={urlTitle}
                  onChange={(e) => setUrlTitle(e.target.value)}
                />
                <button className="btn btn-primary w-100" disabled={ingestingUrl}>
                  {ingestingUrl ? <span className="spinner-border spinner-border-sm me-2" /> : null}
                  Ingest URL
                </button>
              </form>
            </div>
          </div>
        </div>
      </div>

      <div className="card border-0 shadow-sm">
        <div className="card-body p-0">
          {isLoading ? (
            <div className="p-4 text-center"><span className="spinner-border text-primary" /></div>
          ) : data?.items?.length === 0 ? (
            <div className="p-5 text-center text-muted">
              <i className="bi bi-files display-4 d-block mb-2" />
              No documents yet. Upload your first document above.
            </div>
          ) : (
            <table className="table table-hover mb-0">
              <thead className="table-light">
                <tr>
                  <th>Title</th>
                  <th>Type</th>
                  <th>Size</th>
                  <th>Status</th>
                  <th>Chunks</th>
                  <th>Uploaded</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {data?.items?.map((doc) => (
                  <tr key={doc.id}>
                    <td className="fw-medium">{doc.title}</td>
                    <td><span className="badge bg-light text-dark">{doc.file_type.toUpperCase()}</span></td>
                    <td className="text-muted small">{formatBytes(doc.file_size)}</td>
                    <td>
                      <span className={`badge bg-${STATUS_BADGE[doc.status] || "secondary"}`}>
                        {doc.status}
                      </span>
                    </td>
                    <td className="text-muted small">{doc.chunk_count}</td>
                    <td className="text-muted small">
                      {new Date(doc.created_at).toLocaleDateString()}
                    </td>
                    <td>
                      <button
                        className="btn btn-sm btn-outline-danger"
                        onClick={() => {
                          if (confirm(`Delete "${doc.title}"?`)) deleteMut.mutate(doc.id);
                        }}
                      >
                        <i className="bi bi-trash" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}
