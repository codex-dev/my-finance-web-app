declare module 'd3-geo' {
  export function geoDistance(a: [number, number], b: [number, number]): number;
  export function geoGraticule10(): unknown;
  export function geoInterpolate(a: [number, number], b: [number, number]): (t: number) => [number, number];
  export function geoOrthographic(): any;
  export function geoPath(projection?: any, context?: CanvasRenderingContext2D): (object: unknown) => void;
}
