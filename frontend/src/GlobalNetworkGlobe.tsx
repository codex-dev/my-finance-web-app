import { useEffect, useRef } from 'react';
import type { FeatureCollection, Geometry } from 'geojson';

type Coordinate = [number, number];
type ProjectedPoint = { x: number; y: number; z: number };
type LandData = FeatureCollection;

const RADIANS = Math.PI / 180;
const TILT = 0.4;
const INITIAL_ROTATION = -25 * RADIANS;
// 0.0001 rad/ms is 25% faster than the supplied source's 0.00008 rad/ms.
const ROTATION_RATE = 0.0001;
const HOME: Coordinate = [0, 0];

const LONGITUDE_LINES: Coordinate[][] = [];
for (let longitude = 0; longitude < 360; longitude += 30) {
  const line: Coordinate[] = [];
  for (let latitude = -90; latitude <= 90; latitude += 1) line.push([longitude, latitude]);
  LONGITUDE_LINES.push(line);
}
for (let latitude = -60; latitude <= 60; latitude += 30) {
  const line: Coordinate[] = [];
  for (let longitude = 0; longitude <= 360; longitude += 1) line.push([longitude, latitude]);
  LONGITUDE_LINES.push(line);
}

function project([longitude, latitude]: Coordinate, rotation: number): ProjectedPoint {
  const lat = latitude * RADIANS;
  const lon = longitude * RADIANS + rotation;
  const cosLat = Math.cos(lat);
  const sinLat = Math.sin(lat);
  const sinLon = Math.sin(lon);
  const cosLon = Math.cos(lon);

  return {
    x: cosLat * sinLon,
    y: -(sinLat * Math.cos(TILT) - cosLat * cosLon * Math.sin(TILT)),
    z: sinLat * Math.sin(TILT) + cosLat * cosLon * Math.cos(TILT)
  };
}

function geometryLines(geometry: Geometry): Coordinate[][] {
  switch (geometry.type) {
    case 'Polygon':
      return geometry.coordinates.map(ring => ring as unknown as Coordinate[]);
    case 'MultiPolygon':
      return geometry.coordinates.flatMap(polygon => polygon.map(ring => ring as unknown as Coordinate[]));
    case 'LineString':
      return [geometry.coordinates as unknown as Coordinate[]];
    case 'MultiLineString':
      return geometry.coordinates as unknown as Coordinate[][];
    case 'GeometryCollection':
      return geometry.geometries.flatMap(geometryLines);
    default:
      return [];
  }
}

function splitPaths(
  lines: Coordinate[][],
  rotation: number,
  center: number,
  radius: number
): { front: Path2D; back: Path2D } {
  const front = new Path2D();
  const back = new Path2D();

  for (const line of lines) {
    for (let index = 1; index < line.length; index += 1) {
      const start = line[index - 1];
      const end = line[index];
      let longitudeDelta = end[0] - start[0];
      if (longitudeDelta > 180) longitudeDelta -= 360;
      else if (longitudeDelta < -180) longitudeDelta += 360;
      const latitudeDelta = end[1] - start[1];
      const steps = Math.max(1, Math.ceil(Math.max(Math.abs(longitudeDelta), Math.abs(latitudeDelta)) / 0.5));

      let previous = project(start, rotation);
      for (let step = 1; step <= steps; step += 1) {
        const progress = step / steps;
        const current = project([
          start[0] + longitudeDelta * progress,
          start[1] + latitudeDelta * progress
        ], rotation);
        const path = previous.z + current.z > 0 ? front : back;
        path.moveTo(center + previous.x * radius, center + previous.y * radius);
        path.lineTo(center + current.x * radius, center + current.y * radius);
        previous = current;
      }
    }
  }

  return { front, back };
}

export default function GlobalNetworkGlobe() {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const context = canvas?.getContext('2d');
    if (!canvas || !context) return;

    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
    let landLines: Coordinate[][] = [];
    let animationFrame = 0;
    let disposed = false;
    let isVisible = typeof IntersectionObserver === 'undefined';
    let size = 350;
    let pixelRatio = 1;
    let visibilityObserver: IntersectionObserver | null = null;
    let resizeObserver: ResizeObserver | null = null;
    const animationStart = performance.now();

    const resize = () => {
      const bounds = canvas.getBoundingClientRect();
      size = Math.max(1, Math.min(bounds.width, bounds.height));
      pixelRatio = Math.max(Math.min(window.devicePixelRatio || 1, 3), 720 / size);
      const dimension = Math.round(size * pixelRatio);
      if (canvas.width !== dimension || canvas.height !== dimension) {
        canvas.width = dimension;
        canvas.height = dimension;
      }
      context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
    };

    const draw = (timestamp: number) => {
      animationFrame = 0;
      if (disposed) return;

      const center = size / 2;
      const radius = size * 0.33;
      const scale = size / 600;
      const elapsed = reducedMotion.matches ? 0 : Math.max(0, timestamp - animationStart);
      const rotation = INITIAL_ROTATION + elapsed * ROTATION_RATE;

      context.clearRect(0, 0, size, size);
      context.lineCap = 'round';
      context.lineJoin = 'round';
      const themeStyles = window.getComputedStyle(canvas);
      const palette = {
        primary: themeStyles.getPropertyValue('--globe-primary').trim() || '#1769aa',
        secondary: themeStyles.getPropertyValue('--globe-secondary').trim() || '#087fcb',
        highlight: themeStyles.getPropertyValue('--globe-highlight').trim() || '#005a9c'
      };
      context.strokeStyle = palette.primary;

      const graticule = splitPaths(LONGITUDE_LINES, rotation, center, radius);
      context.lineWidth = 0.8 * scale;
      context.globalAlpha = 0.05;
      context.stroke(graticule.back);
      context.globalAlpha = 0.16;
      context.stroke(graticule.front);

      const coastlines = splitPaths(landLines, rotation, center, radius);
      context.lineWidth = 0.8 * scale;
      context.globalAlpha = 0.13;
      context.stroke(coastlines.back);
      context.lineWidth = 1.3 * scale;
      context.globalAlpha = 0.9;
      context.stroke(coastlines.front);

      context.globalAlpha = 0.35;
      context.lineWidth = 1 * scale;
      context.setLineDash([2 * scale, 7 * scale]);
      context.lineDashOffset = -elapsed * 0.006;
      context.beginPath();
      context.arc(center, center, radius * 1.19, 0, Math.PI * 2);
      context.stroke();

      context.save();
      context.translate(center, center);
      context.rotate(-elapsed * 5e-5);
      context.strokeStyle = palette.secondary;
      context.globalAlpha = 0.65;
      context.lineWidth = 2 * scale;
      context.setLineDash([150 * scale, 40 * scale, 30 * scale, 60 * scale, 220 * scale, 80 * scale]);
      context.lineDashOffset = 0;
      context.beginPath();
      context.arc(0, 0, radius * 1.31, 0, Math.PI * 2);
      context.stroke();
      context.restore();

      context.setLineDash([]);
      context.strokeStyle = palette.primary;
      context.lineWidth = 1.2 * scale;
      for (let index = 0; index < 72; index += 1) {
        const angle = index * Math.PI / 36;
        const major = index % 6 === 0;
        const inner = radius * 1.38;
        const outer = radius * (major ? 1.46 : 1.41);
        context.globalAlpha = major ? 0.8 : 0.3;
        context.beginPath();
        context.moveTo(center + Math.cos(angle) * inner, center + Math.sin(angle) * inner);
        context.lineTo(center + Math.cos(angle) * outer, center + Math.sin(angle) * outer);
        context.stroke();
      }

      const home = project(HOME, rotation);
      if (home.z > 0.05) {
        const x = center + home.x * radius;
        const y = center + home.y * radius;
        const visibility = Math.min(1, home.z * 3);
        const pulse = (elapsed % 2400) / 2400;
        context.globalAlpha = visibility * (1 - pulse) * 0.9;
        context.strokeStyle = palette.highlight;
        context.lineWidth = 1.5 * scale;
        context.beginPath();
        context.arc(x, y, (4 + pulse * 16) * scale, 0, Math.PI * 2);
        context.stroke();

        context.globalAlpha = visibility;
        context.shadowColor = '#55bfff';
        context.shadowBlur = 12 * scale;
        context.fillStyle = palette.highlight;
        context.beginPath();
        context.arc(x, y, 4.5 * scale, 0, Math.PI * 2);
        context.fill();
        context.shadowBlur = 0;
      }

      context.globalAlpha = 1;
      if (!reducedMotion.matches && isVisible) {
        animationFrame = requestAnimationFrame(draw);
      }
    };

    const schedule = () => {
      if (disposed || !isVisible || reducedMotion.matches || animationFrame !== 0) return;
      animationFrame = requestAnimationFrame(draw);
    };

    const onMotionPreferenceChange = () => {
      if (reducedMotion.matches) {
        cancelAnimationFrame(animationFrame);
        animationFrame = 0;
        draw(performance.now());
      } else {
        schedule();
      }
    };

    const onResize = () => {
      resize();
      if (reducedMotion.matches) draw(performance.now());
      else schedule();
    };

    const onVisibilityChange = (visible: boolean) => {
      isVisible = visible;
      if (!visible) {
        cancelAnimationFrame(animationFrame);
        animationFrame = 0;
        return;
      }
      resize();
      if (reducedMotion.matches) draw(performance.now());
      else schedule();
    };

    resize();
    draw(performance.now());

    if (typeof IntersectionObserver !== 'undefined') {
      visibilityObserver = new IntersectionObserver(([entry]) => {
        onVisibilityChange(Boolean(entry?.isIntersecting));
      }, { threshold: 0.01 });
      visibilityObserver.observe(canvas);
    }

    if (typeof ResizeObserver !== 'undefined') {
      resizeObserver = new ResizeObserver(onResize);
      resizeObserver.observe(canvas);
    } else {
      window.addEventListener('resize', onResize);
    }

    reducedMotion.addEventListener?.('change', onMotionPreferenceChange);

    const loadLand = async () => {
      try {
        const response = await fetch('/world-land-50m.geojson', { cache: 'force-cache' });
        if (!response.ok) throw new Error('Unable to load the bundled world coastline data.');
        const data = await response.json() as LandData;
        landLines = data.features.flatMap(feature => feature.geometry ? geometryLines(feature.geometry) : []);
      } catch {
        landLines = [];
      }
      if (!disposed) {
        if (reducedMotion.matches) draw(performance.now());
        else schedule();
      }
    };

    void loadLand();

    return () => {
      disposed = true;
      cancelAnimationFrame(animationFrame);
      visibilityObserver?.disconnect();
      resizeObserver?.disconnect();
      reducedMotion.removeEventListener?.('change', onMotionPreferenceChange);
      window.removeEventListener('resize', onResize);
    };
  }, []);

  return (
    <div className="hero-art global-network" aria-hidden="true">
      <canvas ref={canvasRef} className="globe-canvas" />
    </div>
  );
}
