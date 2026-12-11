import { useEffect, useRef } from "react";
import L from "leaflet";
import { useMap } from "react-leaflet";

const GRADIENT = { 0.05: "#22c55e", 0.3: "#eab308", 0.5: "#f97316", 0.75: "#dc2626", 1.0: "#7f1d1d" };

/** Wraps leaflet.heat. Radius is kept in real-world metres so the glow reads as a corridor at any zoom. */
export default function HeatLayer({ points, radiusMeters }) {
  const map = useMap();
  const layerRef = useRef(null);
  const pointsRef = useRef(points);
  const radiusRef = useRef(radiusMeters);
  pointsRef.current = points;
  radiusRef.current = radiusMeters;

  useEffect(() => {
    let cancelled = false;
    const applyRadius = () => {
      if (!layerRef.current) return;
      const mpp = (156543.03 * Math.cos((map.getCenter().lat * Math.PI) / 180)) / 2 ** map.getZoom();
      const px = Math.min(Math.max(radiusRef.current / mpp, 8), 90);
      layerRef.current.setOptions({ radius: px, blur: px * 0.8 });
    };
    (async () => {
      window.L = L; // leaflet.heat expects a global L
      await import("leaflet.heat");
      if (cancelled) return;
      // maxZoom: 1 disables leaflet.heat's zoom-dependent intensity scaling
      layerRef.current = L.heatLayer(pointsRef.current, {
        radius: 30, blur: 24, maxZoom: 1, max: 1.0, minOpacity: 0, gradient: GRADIENT,
      }).addTo(map);
      applyRadius();
    })();
    map.on("zoomend", applyRadius);
    return () => {
      cancelled = true;
      map.off("zoomend", applyRadius);
      if (layerRef.current) map.removeLayer(layerRef.current);
      layerRef.current = null;
    };
  }, [map]);

  useEffect(() => {
    if (layerRef.current) layerRef.current.setLatLngs(points);
  }, [points]);

  return null;
}
