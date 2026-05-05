import * as nifti from "nifti-reader-js";

export interface NiftiVolume {
  width: number;
  height: number;
  depth: number;
  data: Float32Array;
  min: number;
  max: number;
}

export async function loadNiftiVolumeFromUrl(url: string): Promise<NiftiVolume> {
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`NIfTI download failed: ${response.status}`);
  }
  return loadNiftiVolumeFromArrayBuffer(await response.arrayBuffer());
}

export function loadNiftiVolumeFromArrayBuffer(buffer: ArrayBuffer): NiftiVolume {
  let data = buffer;
  if (nifti.isCompressed(data)) {
    data = nifti.decompress(data) as ArrayBuffer;
  }
  const header = nifti.readHeader(data);
  const image = nifti.readImage(header, data);
  const width = header.dims[1];
  const height = header.dims[2];
  const depth = header.dims[3];
  const values = toFloat32Array(image, header.datatypeCode, header.littleEndian);
  const slope = header.scl_slope || 1;
  const intercept = header.scl_inter || 0;
  let min = Number.POSITIVE_INFINITY;
  let max = Number.NEGATIVE_INFINITY;
  for (let index = 0; index < values.length; index += 1) {
    const value = values[index] * slope + intercept;
    values[index] = value;
    if (Number.isFinite(value)) {
      min = Math.min(min, value);
      max = Math.max(max, value);
    }
  }
  if (!Number.isFinite(min) || !Number.isFinite(max) || min === max) {
    min = 0;
    max = 1;
  }
  return { width, height, depth, data: values, min, max };
}

export function voxelIndex(volume: Pick<NiftiVolume, "width" | "height">, x: number, y: number, z: number): number {
  return z * volume.width * volume.height + y * volume.width + x;
}

function toFloat32Array(image: ArrayBuffer, datatypeCode: number, littleEndian: boolean): Float32Array {
  const countByBits: Record<number, number> = {
    2: 8,
    4: 16,
    8: 32,
    16: 32,
    64: 64,
    256: 8,
    512: 16,
    768: 32,
  };
  const bits = countByBits[datatypeCode];
  if (!bits) {
    throw new Error(`Unsupported NIfTI datatype code ${datatypeCode}`);
  }
  const count = image.byteLength / (bits / 8);
  const result = new Float32Array(count);
  const view = new DataView(image);
  for (let index = 0; index < count; index += 1) {
    const offset = index * (bits / 8);
    switch (datatypeCode) {
      case 2:
        result[index] = view.getUint8(offset);
        break;
      case 4:
        result[index] = view.getInt16(offset, littleEndian);
        break;
      case 8:
        result[index] = view.getInt32(offset, littleEndian);
        break;
      case 16:
        result[index] = view.getFloat32(offset, littleEndian);
        break;
      case 64:
        result[index] = view.getFloat64(offset, littleEndian);
        break;
      case 256:
        result[index] = view.getInt8(offset);
        break;
      case 512:
        result[index] = view.getUint16(offset, littleEndian);
        break;
      case 768:
        result[index] = view.getUint32(offset, littleEndian);
        break;
      default:
        throw new Error(`Unsupported NIfTI datatype code ${datatypeCode}`);
    }
  }
  return result;
}
