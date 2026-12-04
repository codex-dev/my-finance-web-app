import { useEffect, useRef } from 'react';

type Point = { x: number; y: number };
type FlowRoute = { start: Point; end: Point; control1: Point; control2: Point; income: boolean; phase: number };

const NODE_ANGLES = [-150, -90, -30, 30, 90, 150];
const TAU = Math.PI * 2;

function cubicPoint(route: FlowRoute, progress: number): Point {
  const t = progress;
  const inverse = 1 - t;
  return {
    x: inverse ** 3 * route.start.x + 3 * inverse ** 2 * t * route.control1.x + 3 * inverse * t ** 2 * route.control2.x + t ** 3 * route.end.x,
    y: inverse ** 3 * route.start.y + 3 * inverse ** 2 * t * route.control1.y + 3 * inverse * t ** 2 * route.control2.y + t ** 3 * route.end.y
  };
}

function makeRoute(node: Point, hub: Point, income: boolean, phase: number): FlowRoute {
  const start = income ? node : hub;
  const end = income ? hub : node;
  const dx = end.x - start.x;
  const dy = end.y - start.y;
  const bend = (phase % 2 === 0 ? 1 : -1) * 12;
  const perpendicularX = -dy / Math.max(1, Math.hypot(dx, dy));
  const perpendicularY = dx / Math.max(1, Math.hypot(dx, dy));
  return {
    start,
    end,
    control1: { x: start.x + dx * 0.32 + perpendicularX * bend, y: start.y + dy * 0.32 + perpendicularY * bend },
    control2: { x: start.x + dx * 0.72 + perpendicularX * bend, y: start.y + dy * 0.72 + perpendicularY * bend },
    income,
    phase
  };
}

export default function GlobalNetworkGlobe() {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const context = canvas?.getContext('2d');
    if (!canvas || !context) return;

    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
    let frame = 0;
    let disposed = false;
    let visible = typeof IntersectionObserver === 'undefined';
    let size = 350;
    let pixelRatio = 1;
    let resizeObserver: ResizeObserver | null = null;
    let visibilityObserver: IntersectionObserver | null = null;
    const startedAt = performance.now();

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
      frame = 0;
      if (disposed) return;

      const elapsed = reducedMotion.matches ? 0 : Math.max(0, timestamp - startedAt);
      const scale = size / 350;
      const center = { x: size / 2, y: size / 2 };
      const hub = { x: center.x, y: center.y };
      const nodeRadius = size * 0.34;
      const coreWidth = size * 0.115;
      const color = window.getComputedStyle(canvas).getPropertyValue('--globe-color').trim() || '#1769aa';
      const nodes = NODE_ANGLES.map(angle => {
        const radians = angle * Math.PI / 180;
        return { x: center.x + Math.cos(radians) * nodeRadius, y: center.y + Math.sin(radians) * nodeRadius };
      });
      const routes = nodes.map((node, index) => makeRoute(node, hub, index % 2 === 0, index));

      context.clearRect(0, 0, size, size);
      context.lineCap = 'round';
      context.lineJoin = 'round';
      context.strokeStyle = color;
      context.fillStyle = color;

      // A fine orbital guide gives the financial network a coherent perimeter.
      context.save();
      context.globalAlpha = 0.14;
      context.lineWidth = 0.75 * scale;
      context.setLineDash([2 * scale, 6 * scale]);
      context.beginPath();
      context.arc(center.x, center.y, size * 0.455, 0, TAU);
      context.stroke();
      context.restore();

      // Account-to-ledger links: alternating paths represent incoming and outgoing flows.
      routes.forEach((route, index) => {
        context.beginPath();
        context.moveTo(route.start.x, route.start.y);
        context.bezierCurveTo(route.control1.x, route.control1.y, route.control2.x, route.control2.y, route.end.x, route.end.y);
        context.globalAlpha = route.income ? 0.38 : 0.24;
        context.lineWidth = 0.85 * scale;
        context.setLineDash(route.income ? [3 * scale, 5 * scale] : [1.5 * scale, 6 * scale]);
        context.lineDashOffset = route.income ? -elapsed * 0.012 : elapsed * 0.009;
        context.stroke();

        // A moving point travels along each route to show the direction of money flow.
        const progress = (elapsed / (route.income ? 5200 : 6100) + index * 0.19) % 1;
        const particle = cubicPoint(route, progress);
        const glow = 0.55 + 0.45 * Math.sin(elapsed / 360 + index);
        context.setLineDash([]);
        context.globalAlpha = 0.28 + glow * 0.55;
        context.beginPath();
        context.arc(particle.x, particle.y, (2.1 + glow * 0.9) * scale, 0, TAU);
        context.fill();

        context.globalAlpha = 0.22;
        context.beginPath();
        context.arc(particle.x, particle.y, (5 + glow * 2) * scale, 0, TAU);
        context.stroke();
      });

      // Account endpoints pulse gently without introducing a second accent colour.
      nodes.forEach((node, index) => {
        const pulse = 0.5 + 0.5 * Math.sin(elapsed / 900 + index * 1.1);
        context.globalAlpha = 0.16 + pulse * 0.13;
        context.lineWidth = 0.8 * scale;
        context.beginPath();
        context.arc(node.x, node.y, (7 + pulse * 2.5) * scale, 0, TAU);
        context.stroke();
        context.globalAlpha = 0.72 + pulse * 0.2;
        context.beginPath();
        context.arc(node.x, node.y, (2.6 + pulse * 0.7) * scale, 0, TAU);
        context.fill();
        context.globalAlpha = 0.22;
        context.beginPath();
        context.moveTo(node.x - 5 * scale, node.y);
        context.lineTo(node.x + 5 * scale, node.y);
        context.moveTo(node.x, node.y - 5 * scale);
        context.lineTo(node.x, node.y + 5 * scale);
        context.stroke();
      });

      // Central wireframe ledger: an isometric, open-sided cube with a ledger mark.
      const top = [
        { x: hub.x, y: hub.y - coreWidth * 0.62 },
        { x: hub.x + coreWidth, y: hub.y - coreWidth * 0.08 },
        { x: hub.x, y: hub.y + coreWidth * 0.46 },
        { x: hub.x - coreWidth, y: hub.y - coreWidth * 0.08 }
      ];
      context.globalAlpha = 0.72;
      context.lineWidth = 1.15 * scale;
      context.setLineDash([]);
      context.beginPath();
      context.moveTo(top[0].x, top[0].y);
      top.slice(1).forEach(point => context.lineTo(point.x, point.y));
      context.closePath();
      context.moveTo(top[3].x, top[3].y);
      context.lineTo(top[3].x, top[3].y + coreWidth * 0.9);
      context.lineTo(hub.x, hub.y + coreWidth * 1.42);
      context.lineTo(top[2].x, top[2].y + coreWidth * 0.9);
      context.lineTo(top[2].x, top[2].y);
      context.moveTo(top[1].x, top[1].y);
      context.lineTo(top[1].x, top[1].y + coreWidth * 0.9);
      context.lineTo(hub.x, hub.y + coreWidth * 1.42);
      context.stroke();

      // Three ledger entries make the central object read as a finance record, not a generic node.
      context.globalAlpha = 0.88;
      context.lineWidth = 1.25 * scale;
      [-0.18, 0, 0.18].forEach((offset, index) => {
        const y = hub.y + offset * coreWidth;
        context.beginPath();
        context.moveTo(hub.x - coreWidth * 0.42, y);
        context.lineTo(hub.x + coreWidth * (index === 1 ? 0.2 : 0.42), y);
        context.stroke();
      });
      context.globalAlpha = 0.42;
      context.lineWidth = 0.8 * scale;
      context.beginPath();
      context.moveTo(hub.x, hub.y - coreWidth * 0.62);
      context.lineTo(hub.x, hub.y + coreWidth * 1.42);
      context.stroke();

      // Subtle registration ticks reinforce the technical wireframe aesthetic.
      context.globalAlpha = 0.26;
      context.lineWidth = 0.8 * scale;
      for (let index = 0; index < 24; index += 1) {
        const angle = index * TAU / 24;
        const inner = size * 0.435;
        const outer = inner + (index % 3 === 0 ? 5 : 2.5) * scale;
        context.beginPath();
        context.moveTo(center.x + Math.cos(angle) * inner, center.y + Math.sin(angle) * inner);
        context.lineTo(center.x + Math.cos(angle) * outer, center.y + Math.sin(angle) * outer);
        context.stroke();
      }

      context.globalAlpha = 1;
      context.setLineDash([]);
      if (!reducedMotion.matches && visible) frame = requestAnimationFrame(draw);
    };

    const schedule = () => {
      if (disposed || !visible || reducedMotion.matches || frame) return;
      frame = requestAnimationFrame(draw);
    };

    const onMotionChange = () => {
      if (reducedMotion.matches) {
        cancelAnimationFrame(frame);
        frame = 0;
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

    const onVisibility = (nextVisible: boolean) => {
      visible = nextVisible;
      if (!visible) {
        cancelAnimationFrame(frame);
        frame = 0;
        return;
      }
      resize();
      if (reducedMotion.matches) draw(performance.now());
      else schedule();
    };

    resize();
    draw(performance.now());

    if (typeof IntersectionObserver !== 'undefined') {
      visibilityObserver = new IntersectionObserver(([entry]) => onVisibility(Boolean(entry?.isIntersecting)), { threshold: 0.01 });
      visibilityObserver.observe(canvas);
    }
    if (typeof ResizeObserver !== 'undefined') {
      resizeObserver = new ResizeObserver(onResize);
      resizeObserver.observe(canvas);
    } else {
      window.addEventListener('resize', onResize);
    }
    reducedMotion.addEventListener?.('change', onMotionChange);

    return () => {
      disposed = true;
      cancelAnimationFrame(frame);
      visibilityObserver?.disconnect();
      resizeObserver?.disconnect();
      reducedMotion.removeEventListener?.('change', onMotionChange);
      window.removeEventListener('resize', onResize);
    };
  }, []);

  return (
    <div className="hero-art global-network" aria-hidden="true">
      <canvas ref={canvasRef} className="globe-canvas" />
    </div>
  );
}
