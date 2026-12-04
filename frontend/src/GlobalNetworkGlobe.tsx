import { useEffect, useRef } from 'react';
import { geoDistance, geoGraticule10, geoInterpolate, geoOrthographic, geoPath } from 'd3-geo';
import type { FeatureCollection } from 'geojson';

type Position = [number, number];
type LandData = FeatureCollection;
type NetworkNode = { name: string; coordinates: Position };

const NETWORK_NODES: NetworkNode[] = [
  { name: 'San Francisco', coordinates: [-122.42, 37.77] },
  { name: 'New York', coordinates: [-74.01, 40.71] },
  { name: 'London', coordinates: [-0.12, 51.51] },
  { name: 'Colombo', coordinates: [79.86, 6.93] },
  { name: 'Singapore', coordinates: [103.82, 1.35] },
  { name: 'Tokyo', coordinates: [139.69, 35.68] },
  { name: 'Sydney', coordinates: [151.21, -33.87] },
  { name: 'São Paulo', coordinates: [-46.63, -23.55] }
];

const NETWORK_LINKS: [number, number][] = [
  [0, 1], [1, 2], [2, 3], [3, 4], [4, 5], [5, 6], [2, 7], [0, 5], [1, 4]
];

// Match the supplied reference animation: 0.00008 radians per millisecond.
const ROTATION_RATE_RADIANS_PER_MS = 0.00008;
const INITIAL_ROTATION_DEGREES = -25;
const REDUCED_MOTION_ROTATION_DEGREES = -24;
const DEGREES_PER_RADIAN = 180 / Math.PI;

export default function GlobalNetworkGlobe() {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const context = canvas?.getContext('2d');
    if (!canvas || !context) return;

    const globeElement = canvas.closest('.global-network') as HTMLElement | null;
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

    let land: LandData | null = null;
    let animationFrame = 0;
    let lastFrame = 0;
    let disposed = false;
    let isVisible = typeof IntersectionObserver === 'undefined';
    const animationStart = performance.now();
    let visibilityObserver: IntersectionObserver | null = null;
    let resizeObserver: ResizeObserver | null = null;

    const schedule = () => {
      if (disposed || !isVisible || reducedMotion.matches || animationFrame !== 0) return;
      animationFrame = requestAnimationFrame(draw);
    };

    const draw = (timestamp: number) => {
      animationFrame = 0;
      if (disposed) return;
      // Preserve the previous renderer's ~31 FPS ceiling while keeping rotation time-based.
      if (!reducedMotion.matches && timestamp - lastFrame < 32) {
        schedule();
        return;
      }
      lastFrame = timestamp;

      const bounds = canvas.getBoundingClientRect();
      const width = Math.max(1, bounds.width);
      const height = Math.max(1, bounds.height);
      const pixelRatio = Math.min(window.devicePixelRatio || 1, 2);
      const pixelWidth = Math.round(width * pixelRatio);
      const pixelHeight = Math.round(height * pixelRatio);
      if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
        canvas.width = pixelWidth;
        canvas.height = pixelHeight;
      }
      context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
      context.clearRect(0, 0, width, height);

      const centerX = width / 2;
      const centerY = height / 2;
      const radius = Math.min(width * 0.36, height * 0.405);
      const tilt = -14;
      const elapsed = reducedMotion.matches ? 0 : Math.max(0, timestamp - animationStart);
      const currentRotation = reducedMotion.matches
        ? REDUCED_MOTION_ROTATION_DEGREES
        : ((INITIAL_ROTATION_DEGREES + elapsed * ROTATION_RATE_RADIANS_PER_MS * DEGREES_PER_RADIAN) % 360);
      const projection = geoOrthographic()
        .translate([centerX, centerY])
        .scale(radius)
        .rotate([currentRotation, tilt, 0])
        .clipAngle(90);
      const path = geoPath(projection, context);

      const atmosphere = context.createRadialGradient(centerX, centerY, radius * 0.78, centerX, centerY, radius * 1.2);
      atmosphere.addColorStop(0, 'rgba(42, 166, 255, 0.17)');
      atmosphere.addColorStop(0.72, 'rgba(30, 132, 239, 0.09)');
      atmosphere.addColorStop(1, 'rgba(30, 132, 239, 0)');
      context.beginPath();
      context.arc(centerX, centerY, radius * 1.2, 0, Math.PI * 2);
      context.fillStyle = atmosphere;
      context.fill();

      const ocean = context.createRadialGradient(centerX - radius * 0.35, centerY - radius * 0.42, radius * 0.05, centerX, centerY, radius * 1.08);
      ocean.addColorStop(0, '#123d68');
      ocean.addColorStop(0.55, '#092746');
      ocean.addColorStop(1, '#031326');
      context.beginPath();
      context.arc(centerX, centerY, radius, 0, Math.PI * 2);
      context.fillStyle = ocean;
      context.fill();
      context.save();
      context.beginPath();
      context.arc(centerX, centerY, radius, 0, Math.PI * 2);
      context.clip();

      context.beginPath();
      path(geoGraticule10());
      context.strokeStyle = 'rgba(91, 184, 238, 0.19)';
      context.lineWidth = 0.65;
      context.stroke();

      if (land) {
        const landFill = context.createLinearGradient(centerX - radius, centerY - radius, centerX + radius, centerY + radius);
        landFill.addColorStop(0, '#2b82b7');
        landFill.addColorStop(0.52, '#145b8c');
        landFill.addColorStop(1, '#0a365f');
        context.beginPath();
        path(land);
        context.fillStyle = landFill;
        context.fill();

        context.beginPath();
        path(land);
        context.strokeStyle = 'rgba(75, 190, 255, 0.23)';
        context.lineWidth = 4.2;
        context.shadowColor = 'rgba(41, 166, 255, 0.7)';
        context.shadowBlur = 9;
        context.stroke();
        context.shadowBlur = 0;
        context.beginPath();
        path(land);
        context.strokeStyle = 'rgba(139, 224, 255, 0.9)';
        context.lineWidth = 0.9;
        context.stroke();
      }

      for (let index = 0; index < NETWORK_LINKS.length; index += 1) {
        const [fromIndex, toIndex] = NETWORK_LINKS[index];
        const interpolate = geoInterpolate(NETWORK_NODES[fromIndex].coordinates, NETWORK_NODES[toIndex].coordinates);
        const coordinates: Position[] = Array.from({ length: 64 }, (_, pointIndex) => interpolate(pointIndex / 63) as Position);
        context.beginPath();
        path({ type: 'LineString', coordinates });
        context.setLineDash([2.5, 5.5]);
        context.lineDashOffset = reducedMotion.matches ? 0 : -timestamp * (0.012 + index * 0.0007);
        context.strokeStyle = index % 3 === 0 ? 'rgba(132, 235, 255, 0.94)' : 'rgba(64, 184, 255, 0.78)';
        context.lineWidth = 1.25;
        context.shadowColor = 'rgba(64, 190, 255, 0.8)';
        context.shadowBlur = 5;
        context.stroke();
        context.shadowBlur = 0;
      }
      context.setLineDash([]);
      context.lineDashOffset = 0;

      const centerCoordinate: Position = [-currentRotation, -tilt];
      NETWORK_NODES.forEach((node, index) => {
        if (geoDistance(node.coordinates, centerCoordinate) >= Math.PI / 2 - 0.015) return;
        const point = projection(node.coordinates);
        if (!point) return;
        const pulse = reducedMotion.matches ? 0.3 : (Math.sin(timestamp / 470 + index * 1.23) + 1) / 2;
        const [x, y] = point;
        context.beginPath();
        context.arc(x, y, 4 + pulse * 5, 0, Math.PI * 2);
        context.strokeStyle = 'rgba(104, 219, 255, ' + (0.22 + pulse * 0.36) + ')';
        context.lineWidth = 1.2;
        context.stroke();
        context.beginPath();
        context.arc(x, y, 2.5, 0, Math.PI * 2);
        context.fillStyle = '#d5f8ff';
        context.shadowColor = '#42c5ff';
        context.shadowBlur = 10;
        context.fill();
        context.shadowBlur = 0;
      });

      const highlight = context.createRadialGradient(centerX - radius * 0.35, centerY - radius * 0.45, 0, centerX - radius * 0.25, centerY - radius * 0.35, radius * 0.85);
      highlight.addColorStop(0, 'rgba(111, 207, 255, 0.1)');
      highlight.addColorStop(1, 'rgba(7, 24, 43, 0)');
      context.beginPath();
      context.arc(centerX, centerY, radius, 0, Math.PI * 2);
      context.fillStyle = highlight;
      context.fill();
      context.restore();

      context.beginPath();
      context.arc(centerX, centerY, radius + 0.8, 0, Math.PI * 2);
      context.strokeStyle = 'rgba(126, 216, 255, 0.82)';
      context.lineWidth = 1.1;
      context.shadowColor = 'rgba(46, 172, 255, 0.65)';
      context.shadowBlur = 12;
      context.stroke();
      context.shadowBlur = 0;

      if (!reducedMotion.matches && isVisible) schedule();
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
      if (reducedMotion.matches) draw(performance.now());
      else schedule();
    };

    const onVisibilityChange = (visible: boolean) => {
      isVisible = visible;
      globeElement?.classList.toggle('is-in-view', visible);
      if (!visible) {
        cancelAnimationFrame(animationFrame);
        animationFrame = 0;
        return;
      }
      if (reducedMotion.matches) draw(performance.now());
      else schedule();
    };

    const loadLand = async () => {
      try {
        const response = await fetch('/world-land-50m.geojson', { cache: 'force-cache' });
        if (!response.ok) throw new Error('Unable to load the bundled world coastline data.');
        land = await response.json() as LandData;
      } catch {
        land = null;
      }
      if (!disposed) {
        if (reducedMotion.matches) draw(performance.now());
        else schedule();
      }
    };

    if (typeof IntersectionObserver !== 'undefined') {
      visibilityObserver = new IntersectionObserver(([entry]) => {
        onVisibilityChange(Boolean(entry?.isIntersecting));
      }, { threshold: 0.01 });
      visibilityObserver.observe(globeElement ?? canvas);
    } else {
      onVisibilityChange(true);
    }

    if (typeof ResizeObserver !== 'undefined') {
      resizeObserver = new ResizeObserver(onResize);
      resizeObserver.observe(globeElement ?? canvas);
    } else {
      window.addEventListener('resize', onResize);
    }

    reducedMotion.addEventListener?.('change', onMotionPreferenceChange);
    void loadLand();
    if (reducedMotion.matches) draw(performance.now());
    else schedule();

    return () => {
      disposed = true;
      cancelAnimationFrame(animationFrame);
      visibilityObserver?.disconnect();
      resizeObserver?.disconnect();
      reducedMotion.removeEventListener?.('change', onMotionPreferenceChange);
      window.removeEventListener('resize', onResize);
      globeElement?.classList.remove('is-in-view');
    };
  }, []);

  return (
    <div className="hero-art global-network" aria-hidden="true">
      <svg className="globe-orbits" viewBox="0 0 560 380" focusable="false">
        <ellipse className="globe-orbit globe-orbit-a" cx="280" cy="190" rx="238" ry="154" />
        <ellipse className="globe-orbit globe-orbit-b" cx="280" cy="190" rx="210" ry="174" />
        <ellipse className="globe-orbit globe-orbit-c" cx="280" cy="190" rx="247" ry="102" />
      </svg>
      <canvas ref={canvasRef} className="globe-canvas" />
    </div>
  );
}
