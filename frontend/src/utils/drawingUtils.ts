import type { MaskShape } from "./segmentationMaskUtils";
import { maskIndex } from "./segmentationMaskUtils";

export interface ImagePoint {
  x: number;
  y: number;
}

export function drawCircularBrush(
  mask: Uint8Array,
  shape: MaskShape,
  z: number,
  centerX: number,
  centerY: number,
  radius: number,
  labelValue: 0 | 1,
): void {
  stampCircle(mask, shape, z, centerX, centerY, radius, labelValue);
}

export function stampCircle(
  mask: Uint8Array,
  shape: MaskShape,
  z: number,
  centerX: number,
  centerY: number,
  radius: number,
  labelValue: 0 | 1,
): void {
  if (z < 0 || z >= shape.depth) {
    return;
  }
  const r = Math.max(0.5, radius);
  const minX = Math.max(0, Math.floor(centerX - r));
  const maxX = Math.min(shape.width - 1, Math.ceil(centerX + r));
  const minY = Math.max(0, Math.floor(centerY - r));
  const maxY = Math.min(shape.height - 1, Math.ceil(centerY + r));
  const r2 = r * r;
  for (let y = minY; y <= maxY; y += 1) {
    for (let x = minX; x <= maxX; x += 1) {
      const dx = x + 0.5 - centerX;
      const dy = y + 0.5 - centerY;
      if (dx * dx + dy * dy <= r2) {
        mask[maskIndex(shape, x, y, z)] = labelValue;
      }
    }
  }
}

export function interpolateStrokePoints(previous: ImagePoint, current: ImagePoint, spacing: number): ImagePoint[] {
  const dx = current.x - previous.x;
  const dy = current.y - previous.y;
  const distance = Math.hypot(dx, dy);
  const safeSpacing = Math.max(1, spacing);
  const steps = Math.max(1, Math.ceil(distance / safeSpacing));
  const points: ImagePoint[] = [];
  for (let index = 1; index <= steps; index += 1) {
    const t = index / steps;
    points.push({
      x: previous.x + dx * t,
      y: previous.y + dy * t,
    });
  }
  return points;
}

export function applyStroke(
  mask: Uint8Array,
  shape: MaskShape,
  z: number,
  previous: ImagePoint | null,
  current: ImagePoint,
  radius: number,
  labelValue: 0 | 1,
): ImagePoint {
  const spacing = Math.max(1, radius * 0.35);
  const points = previous ? interpolateStrokePoints(previous, current, spacing) : [current];
  for (const point of points) {
    stampCircle(mask, shape, z, point.x, point.y, radius, labelValue);
  }
  return current;
}
