export interface MaskShape {
  width: number;
  height: number;
  depth: number;
}

export function createEmptyMask(shape: MaskShape): Uint8Array {
  return new Uint8Array(shape.width * shape.height * shape.depth);
}

export function maskIndex(shape: Pick<MaskShape, "width" | "height">, x: number, y: number, z: number): number {
  return z * shape.width * shape.height + y * shape.width + x;
}

export function hasSegmentedVoxels(mask: Uint8Array): boolean {
  return mask.some((value) => value > 0);
}

export function sliceCopy(mask: Uint8Array, shape: MaskShape, z: number): Uint8Array {
  const start = z * shape.width * shape.height;
  return mask.slice(start, start + shape.width * shape.height);
}

export function writeSlice(mask: Uint8Array, shape: MaskShape, z: number, slice: Uint8Array): Uint8Array {
  const next = new Uint8Array(mask);
  next.set(slice, z * shape.width * shape.height);
  return next;
}
