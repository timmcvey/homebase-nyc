"use client";

import { useEffect, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";

const STYLE_URL =
  process.env.NEXT_PUBLIC_MAPLIBRE_STYLE ||
  "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json";

// Center on NYC
const NYC_CENTER: [number, number] = [-73.98, 40.735];
const NYC_ZOOM = 11;

export default function Map() {
  const mapContainer = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [mapLoaded, setMapLoaded] = useState(false);

  useEffect(() => {
    if (!mapContainer.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: mapContainer.current,
      style: STYLE_URL,
      center: NYC_CENTER,
      zoom: NYC_ZOOM,
      minZoom: 9,
      maxZoom: 18,
      attributionControl: false,
    });

    map.addControl(
      new maplibregl.NavigationControl({ showCompass: true }),
      "bottom-right"
    );

    map.addControl(
      new maplibregl.AttributionControl({ compact: true }),
      "bottom-left"
    );

    map.on("load", () => {
      setMapLoaded(true);
      console.log("✓ Map loaded");
    });

    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  return (
    <div className="map-container">
      <div ref={mapContainer} style={{ width: "100%", height: "100%" }} />
      {!mapLoaded && (
        <div className="map-loading">
          <div className="map-loading__spinner" />
          <span>Loading map...</span>
        </div>
      )}
    </div>
  );
}
