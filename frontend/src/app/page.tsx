"use client";

import { useEffect, useState } from "react";
import Header from "@/components/Header";
import Sidebar from "@/components/Sidebar";

export default function Home() {
  const [MapComponent, setMapComponent] = useState<React.ComponentType | null>(
    null
  );

  useEffect(() => {
    // Dynamically import MapLibre component only on the client
    import("@/components/Map").then((mod) => {
      setMapComponent(() => mod.default);
    });
  }, []);

  return (
    <div className="app-layout">
      <Header />
      <div className="app-body">
        <Sidebar />
        {MapComponent ? (
          <MapComponent />
        ) : (
          <div
            className="map-container"
            style={{ background: "var(--bg-primary)" }}
          >
            <div className="map-loading">
              <div className="map-loading__spinner" />
              <span>Loading map...</span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
