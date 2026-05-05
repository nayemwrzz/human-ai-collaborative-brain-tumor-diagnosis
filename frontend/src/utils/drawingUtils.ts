import type { MaskShape } from "./segmentationMaskUtils";
import { maskIndex } from "./segmentationMaskUtils";

export function drawCircularBrush(
  mask: Uint8Array,
  shape: MaskShape,
  z: number,
  centerX: number,
  centerY: number,
  radius: number,
  labelValue: 0 | 1,
): void {
  const r = Math.max(1, Math.round(radius));
  const minX = Math.max(0, Math.floor(centerX - r));
  const maxX = Math.min(shape.width - 1, Math.ceil(centerX + r));
  const minY = Math.max(0, Math.floor(centerY - r));
  const maxY = Math.min(shape.height - 1, Math.ceil(centerY + r));
  const r2 = r * r;
  for (let y = minY; y <= maxY; y += 1) {
    for (let x = minX; x <= maxX; x += 1) {
      const dx = x - centerX;
      const dy = y - centerY;
      if (dx * dx + dy * dy <= r2) {
        mask[maskIndex(shape, x, y, z)] = labelValue;
      }
    }
  }
}
