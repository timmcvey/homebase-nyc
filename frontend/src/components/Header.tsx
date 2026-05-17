"use client";

import { useEffect, useState } from "react";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function Header() {
  const [apiStatus, setApiStatus] = useState<"loading" | "healthy" | "error">(
    "loading"
  );

  useEffect(() => {
    const checkHealth = async () => {
      try {
        const res = await fetch(`${API_URL}/api/health`);
        if (res.ok) {
          setApiStatus("healthy");
        } else {
          setApiStatus("error");
        }
      } catch {
        setApiStatus("error");
      }
    };

    checkHealth();
    // Re-check every 30s
    const interval = setInterval(checkHealth, 30000);
    return () => clearInterval(interval);
  }, []);

  return (
    <header className="app-header">
      <div className="app-header__logo">
        <span className="app-header__logo-icon">🏠</span>
        <span className="text-gradient">HomeBase NYC</span>
      </div>
      <div className="app-header__status">
        <span
          className="app-header__status-dot"
          style={{
            background:
              apiStatus === "healthy"
                ? "var(--accent-success)"
                : apiStatus === "error"
                ? "var(--accent-danger)"
                : "var(--accent-warning)",
          }}
        />
        <span>
          {apiStatus === "healthy"
            ? "API Connected"
            : apiStatus === "error"
            ? "API Offline"
            : "Connecting..."}
        </span>
      </div>
    </header>
  );
}
