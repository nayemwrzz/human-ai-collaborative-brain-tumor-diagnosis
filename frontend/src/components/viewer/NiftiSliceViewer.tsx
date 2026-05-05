import {
  forwardRef,
  useEffect,
  useImperativeHandle,
  useMemo,
  useRef,
  useState,
  type PointerEvent,
} from "react";
import { Minus, Plus, RotateCcw } from "lucide-react";

import type { SegmentationTool } from "../../types/annotation";
import type { CaseFile, Modality } from "../../types/assignment";
import { drawCircularBrush } from "../../utils/drawingUtils";
import { loadNiftiVolumeFromArrayBuffer, loadNiftiVolumeFromUrl, voxelIndex, type NiftiVolume } from "../../utils/niftiUtils";
import {
  createEmptyMask,
  hasSegmentedVoxels,
  sliceCopy,
  writeSlice,
  type MaskShape,
} from "../../utils/segmentationMaskUtils";
import { SegmentationCanvasOverlay } from "./SegmentationCanvasOverlay";
import { SliceNavigator } from "./SliceNavigator";
import { apiClient } from "../../api/client";

export interface SliceInfo {
  currentSlice: number;
  totalSlices: number;
}

export interface NiftiSliceViewerHandle {
  getMaskFile: () => File | null;
  getMaskShape: () => [number, number, number] | null;
  getSourceFileId: () => string | null;
  getCurrentSlice: () => number;
  hasMask: () => boolean;
  undo: () => boolean;
  redo: () => boolean;
  clearCurrentSlice: () => boolean;
  clearFullMask: () => boolean;
}

interface HistoryEntry {
  z: number;
  before: Uint8Array;
  after: Uint8Array;
}

interface NiftiSliceViewerProps {
  files: CaseFile[];
  initialMaskDownloadUrl?: string | null;
  initialMaskFileId?: string | null;
  sliceStart: number;
  sliceEnd: number;
  sliceIndices?: number[];
  activeModality: Modality;
  activeTool: SegmentationTool;
  brushSize: number;
  overlayOpacity: number;
  readOnly?: boolean;
  onStrokeComplete: (tool: SegmentationTool) => void;
  onMaskChanged: (hasMask: boolean) => void;
  onSliceInfoChange: (info: SliceInfo) => void;
  onSliceNavigation: () => void;
}

export const NiftiSliceViewer = forwardRef<NiftiSliceViewerHandle, NiftiSliceViewerProps>(
  function NiftiSliceViewer(
    {
      files,
      initialMaskDownloadUrl,
      initialMaskFileId,
      sliceStart,
      sliceEnd,
      sliceIndices,
      activeModality,
      activeTool,
      brushSize,
      overlayOpacity,
      readOnly = false,
      onStrokeComplete,
      onMaskChanged,
      onSliceInfoChange,
      onSliceNavigation,
    },
    ref,
  ) {
    const imageCanvasRef = useRef<HTMLCanvasElement | null>(null);
    const overlayCanvasRef = useRef<HTMLCanvasElement | null>(null);
    const maskRef = useRef<Uint8Array | null>(null);
    const shapeRef = useRef<MaskShape | null>(null);
    const strokeBeforeRef = useRef<Uint8Array | null>(null);
    const undoRef = useRef<HistoryEntry[]>([]);
    const redoRef = useRef<HistoryEntry[]>([]);
    const [volumes, setVolumes] = useState<Partial<Record<Modality, NiftiVolume>>>({});
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [currentSlice, setCurrentSlice] = useState(0);
    const [isDrawing, setIsDrawing] = useState(false);
    const [revision, setRevision] = useState(0);
    const [zoom, setZoom] = useState(2.5);

    const flairFile = useMemo(() => files.find((file) => file.modality === "FLAIR"), [files]);
    const activeFile = useMemo(() => files.find((file) => file.modality === activeModality), [files, activeModality]);
    const activeVolume = volumes[activeModality];
    const configuredSlices = useMemo(
      () => (sliceIndices?.length ? [...new Set(sliceIndices)].sort((a, b) => a - b) : Array.from({ length: Math.max(0, sliceEnd - sliceStart + 1) }, (_, index) => sliceStart + index)),
      [sliceIndices, sliceStart, sliceEnd],
    );
    const selectedSliceCount = configuredSlices.length;

    function localSliceIndex(slice: number): number {
      return Math.max(0, configuredSlices.indexOf(slice));
    }

    useImperativeHandle(ref, () => ({
      getMaskFile: () => {
        const mask = maskRef.current;
        if (!mask || !hasSegmentedVoxels(mask)) {
          return null;
        }
        const bytes = mask.buffer.slice(mask.byteOffset, mask.byteOffset + mask.byteLength) as ArrayBuffer;
        return new File([new Blob([bytes], { type: "application/octet-stream" })], "mask-volume.bin", {
          type: "application/octet-stream",
        });
      },
      getMaskShape: () => {
        const shape = shapeRef.current;
        return shape ? [shape.width, shape.height, shape.depth] : null;
      },
      getSourceFileId: () => flairFile?.fileId ?? null,
      getCurrentSlice: () => currentSlice,
      hasMask: () => Boolean(maskRef.current && hasSegmentedVoxels(maskRef.current)),
      undo: () => applyHistory(undoRef.current, redoRef.current),
      redo: () => applyHistory(redoRef.current, undoRef.current),
      clearCurrentSlice: () => {
        const mask = maskRef.current;
        const shape = shapeRef.current;
        const localSlice = localSliceIndex(currentSlice);
        if (!mask || !shape) {
          return false;
        }
        const before = sliceCopy(mask, shape, localSlice);
        mask.fill(0, localSlice * shape.width * shape.height, (localSlice + 1) * shape.width * shape.height);
        const after = sliceCopy(mask, shape, localSlice);
        undoRef.current.push({ z: localSlice, before, after });
        redoRef.current = [];
        setRevision((value) => value + 1);
        onMaskChanged(hasSegmentedVoxels(mask));
        return true;
      },
      clearFullMask: () => {
        const mask = maskRef.current;
        if (!mask) {
          return false;
        }
        mask.fill(0);
        undoRef.current = [];
        redoRef.current = [];
        setRevision((value) => value + 1);
        onMaskChanged(false);
        return true;
      },
    }));

    useEffect(() => {
      const load = async () => {
        setLoading(true);
        setError(null);
        try {
          const entries = await Promise.all(
            files
              .filter((file): file is CaseFile & { modality: Modality; downloadUrl: string } =>
                (file.modality === "FLAIR" || file.modality === "T1CE") && Boolean(file.downloadUrl),
              )
              .map(async (file) => [file.modality, await loadVolumeForCaseFile(file)] as const),
          );
          const loaded = Object.fromEntries(entries) as Partial<Record<Modality, NiftiVolume>>;
          setVolumes(loaded);
          const source = loaded.FLAIR ?? loaded.T1CE;
          if (source) {
            const safeSlices = configuredSlices.filter((slice) => slice >= 0 && slice < source.depth);
            if (safeSlices.length === 0) {
              throw new Error("Configured annotation slices are outside this MRI volume.");
            }
            const shape = { width: source.width, height: source.height, depth: safeSlices.length };
            shapeRef.current = shape;
            maskRef.current = await loadInitialMask(shape, safeSlices, initialMaskDownloadUrl, initialMaskFileId);
            setCurrentSlice(safeSlices[0]);
            onSliceInfoChange({ currentSlice: safeSlices[0], totalSlices: shape.depth });
            onMaskChanged(hasSegmentedVoxels(maskRef.current));
          }
        } catch (err) {
          setError(err instanceof Error ? err.message : "Could not load NIfTI volume");
        } finally {
          setLoading(false);
        }
      };
      void load();
    }, [files, initialMaskDownloadUrl, initialMaskFileId, configuredSlices]);

    useEffect(() => {
      if (activeVolume) {
        onSliceInfoChange({ currentSlice, totalSlices: selectedSliceCount });
      }
    }, [activeVolume, currentSlice, selectedSliceCount, onSliceInfoChange]);

    useEffect(() => {
      drawImageSlice();
      drawMaskOverlay();
    }, [activeVolume, currentSlice, revision, overlayOpacity]);

    useEffect(() => {
      if (activeVolume) {
        setZoom(defaultZoomForVolume(activeVolume));
      }
    }, [activeVolume?.width, activeVolume?.height]);

    function applyHistory(from: HistoryEntry[], to: HistoryEntry[]): boolean {
      const entry = from.pop();
      const mask = maskRef.current;
      const shape = shapeRef.current;
      if (!entry || !mask || !shape) {
        return false;
      }
      const current = sliceCopy(mask, shape, entry.z);
      maskRef.current = writeSlice(mask, shape, entry.z, entry.before);
      to.push({ z: entry.z, before: entry.after, after: current });
      setCurrentSlice(configuredSlices[entry.z] ?? configuredSlices[0] ?? 0);
      setRevision((value) => value + 1);
      onMaskChanged(hasSegmentedVoxels(maskRef.current));
      return true;
    }

    function drawImageSlice(): void {
      const canvas = imageCanvasRef.current;
      const volume = activeVolume;
      if (!canvas || !volume) {
        return;
      }
      canvas.width = volume.width;
      canvas.height = volume.height;
      const context = canvas.getContext("2d");
      if (!context) {
        return;
      }
      const image = context.createImageData(volume.width, volume.height);
      const range = volume.max - volume.min || 1;
      for (let y = 0; y < volume.height; y += 1) {
        for (let x = 0; x < volume.width; x += 1) {
          const value = volume.data[voxelIndex(volume, x, y, currentSlice)];
          const gray = Math.max(0, Math.min(255, Math.round(((value - volume.min) / range) * 255)));
          const offset = (y * volume.width + x) * 4;
          image.data[offset] = gray;
          image.data[offset + 1] = gray;
          image.data[offset + 2] = gray;
          image.data[offset + 3] = 255;
        }
      }
      context.putImageData(image, 0, 0);
    }

    function drawMaskOverlay(): void {
      const canvas = overlayCanvasRef.current;
      const shape = shapeRef.current;
      const mask = maskRef.current;
      if (!canvas || !shape || !mask) {
        return;
      }
      canvas.width = shape.width;
      canvas.height = shape.height;
      const context = canvas.getContext("2d");
      if (!context) {
        return;
      }
      const image = context.createImageData(shape.width, shape.height);
      for (let y = 0; y < shape.height; y += 1) {
        for (let x = 0; x < shape.width; x += 1) {
          const localSlice = localSliceIndex(currentSlice);
          const value = localSlice >= 0 && localSlice < shape.depth ? mask[voxelIndex(shape, x, y, localSlice)] : 0;
          const offset = (y * shape.width + x) * 4;
          image.data[offset] = 20;
          image.data[offset + 1] = 184;
          image.data[offset + 2] = 166;
          image.data[offset + 3] = value ? Math.round(overlayOpacity * 255) : 0;
        }
      }
      context.putImageData(image, 0, 0);
    }

    function pointerToVoxel(event: PointerEvent<HTMLCanvasElement>): { x: number; y: number } | null {
      const canvas = overlayCanvasRef.current;
      const shape = shapeRef.current;
      if (!canvas || !shape) {
        return null;
      }
      const rect = canvas.getBoundingClientRect();
      return {
        x: Math.round(((event.clientX - rect.left) / rect.width) * shape.width),
        y: Math.round(((event.clientY - rect.top) / rect.height) * shape.height),
      };
    }

    function drawAtPointer(event: PointerEvent<HTMLCanvasElement>): void {
      const point = pointerToVoxel(event);
      const mask = maskRef.current;
      const shape = shapeRef.current;
      if (readOnly || !point || !mask || !shape) {
        return;
      }
      const labelValue: 0 | 1 = activeTool === "ERASER" ? 0 : 1;
      const radius = activeTool === "PEN" ? Math.max(1, Math.floor(brushSize / 3)) : brushSize;
      drawCircularBrush(mask, shape, localSliceIndex(currentSlice), point.x, point.y, radius, labelValue);
      setRevision((value) => value + 1);
      onMaskChanged(hasSegmentedVoxels(mask));
    }

    function handlePointerDown(event: PointerEvent<HTMLCanvasElement>): void {
      const mask = maskRef.current;
      const shape = shapeRef.current;
      if (readOnly || !mask || !shape) {
        return;
      }
      event.currentTarget.setPointerCapture(event.pointerId);
      strokeBeforeRef.current = sliceCopy(mask, shape, localSliceIndex(currentSlice));
      setIsDrawing(true);
      drawAtPointer(event);
    }

    function completeStroke(): void {
      const mask = maskRef.current;
      const shape = shapeRef.current;
      const before = strokeBeforeRef.current;
      if (!isDrawing || !mask || !shape || !before) {
        setIsDrawing(false);
        return;
      }
      const localSlice = localSliceIndex(currentSlice);
      const after = sliceCopy(mask, shape, localSlice);
      undoRef.current.push({ z: localSlice, before, after });
      redoRef.current = [];
      strokeBeforeRef.current = null;
      setIsDrawing(false);
      onStrokeComplete(activeTool);
    }

    function handleSliceChange(slice: number): void {
      const target = configuredSlices.includes(slice) ? slice : configuredSlices[0];
      if (target !== undefined && target !== currentSlice) {
        setCurrentSlice(target);
        onSliceNavigation();
      }
    }

    function changeZoom(delta: number): void {
      setZoom((value) => Math.max(1, Math.min(5, Math.round((value + delta) * 4) / 4)));
    }

    function resetZoom(): void {
      if (activeVolume) {
        setZoom(defaultZoomForVolume(activeVolume));
      }
    }

    const displayWidth = activeVolume ? Math.round(activeVolume.width * zoom) : 0;
    const displayHeight = activeVolume ? Math.round(activeVolume.height * zoom) : 0;

    return (
      <div className="flex h-full min-h-[700px] flex-col bg-slate-950">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-4 py-3 text-sm text-slate-200">
          <div>
            <span>{activeModality} volume</span>
            <span className="ml-3 text-slate-400">{activeFile?.fileName ?? activeFile?.objectKey ?? "No file selected"}</span>
          </div>
          <div className="flex items-center gap-2">
            <button className="rounded-md border border-slate-700 p-2 hover:bg-slate-800" type="button" onClick={() => changeZoom(-0.25)} disabled={zoom <= 1} title="Zoom out">
              <Minus className="h-4 w-4" />
            </button>
            <span className="min-w-14 text-center font-mono text-xs text-slate-300">{Math.round(zoom * 100)}%</span>
            <button className="rounded-md border border-slate-700 p-2 hover:bg-slate-800" type="button" onClick={() => changeZoom(0.25)} disabled={zoom >= 5} title="Zoom in">
              <Plus className="h-4 w-4" />
            </button>
            <button className="rounded-md border border-slate-700 p-2 hover:bg-slate-800" type="button" onClick={resetZoom} title="Reset zoom">
              <RotateCcw className="h-4 w-4" />
            </button>
          </div>
        </div>
        <div className="relative flex flex-1 items-center justify-center overflow-auto p-4">
          {loading && <div className="text-sm text-slate-300">Loading NIfTI volume...</div>}
          {error && <div className="max-w-md rounded-md border border-red-800 bg-red-950 p-4 text-sm text-red-100">{error}</div>}
          {!loading && !error && activeVolume && (
            <div
              className="relative shrink-0"
              style={{ width: `${displayWidth}px`, height: `${displayHeight}px`, maxWidth: "min(100%, 80vh)", maxHeight: "80vh", aspectRatio: `${activeVolume.width} / ${activeVolume.height}` }}
            >
              <canvas
                ref={imageCanvasRef}
                className="h-full w-full rounded-md border border-slate-800 bg-black"
              />
              <SegmentationCanvasOverlay
                ref={overlayCanvasRef}
                className="absolute inset-0 h-full w-full cursor-crosshair rounded-md"
                onPointerDown={handlePointerDown}
                onPointerMove={(event) => isDrawing && drawAtPointer(event)}
                onPointerUp={completeStroke}
                onPointerCancel={completeStroke}
                onPointerLeave={completeStroke}
              />
            </div>
          )}
        </div>
        <SliceNavigator currentSlice={currentSlice} sliceIndices={configuredSlices} onSliceChange={handleSliceChange} />
      </div>
    );
  },
);

async function loadVolumeForCaseFile(file: CaseFile & { downloadUrl: string }): Promise<NiftiVolume> {
  try {
    return await loadNiftiVolumeFromUrl(file.downloadUrl);
  } catch {
    const response = await apiClient.get<ArrayBuffer>(`/files/${file.fileId}/content`, { responseType: "arraybuffer" });
    return loadNiftiVolumeFromArrayBuffer(response.data);
  }
}

function defaultZoomForVolume(volume: NiftiVolume): number {
  const largestSide = Math.max(volume.width, volume.height);
  if (largestSide <= 0) {
    return 1;
  }
  return Math.max(1, Math.min(5, Math.round((600 / largestSide) * 4) / 4));
}

async function loadInitialMask(
  shape: MaskShape,
  sliceIndices: number[],
  downloadUrl?: string | null,
  fileId?: string | null,
): Promise<Uint8Array> {
  if (!downloadUrl && !fileId) {
    return createEmptyMask(shape);
  }
  try {
    const volume = downloadUrl
      ? await loadNiftiVolumeFromUrl(downloadUrl)
      : await loadVolumeFromAuthenticatedContent(fileId as string);
    if (volume.width !== shape.width || volume.height !== shape.height) {
      return createEmptyMask(shape);
    }
    const mask = createEmptyMask(shape);
    const selectedMask = volume.depth === shape.depth;
    for (let z = 0; z < shape.depth; z += 1) {
      for (let y = 0; y < shape.height; y += 1) {
        for (let x = 0; x < shape.width; x += 1) {
          const sourceZ = selectedMask ? z : sliceIndices[z];
          mask[voxelIndex(shape, x, y, z)] =
            sourceZ !== undefined && sourceZ < volume.depth && volume.data[voxelIndex(volume, x, y, sourceZ)] > 0 ? 1 : 0;
        }
      }
    }
    return mask;
  } catch {
    if (fileId) {
      try {
        const volume = await loadVolumeFromAuthenticatedContent(fileId);
        if (volume.width === shape.width && volume.height === shape.height) {
          const mask = createEmptyMask(shape);
          const selectedMask = volume.depth === shape.depth;
          for (let z = 0; z < shape.depth; z += 1) {
            for (let y = 0; y < shape.height; y += 1) {
              for (let x = 0; x < shape.width; x += 1) {
                const sourceZ = selectedMask ? z : sliceIndices[z];
                mask[voxelIndex(shape, x, y, z)] =
                  sourceZ !== undefined && sourceZ < volume.depth && volume.data[voxelIndex(volume, x, y, sourceZ)] > 0 ? 1 : 0;
              }
            }
          }
          return mask;
        }
      } catch {
        return createEmptyMask(shape);
      }
    }
    return createEmptyMask(shape);
  }
}

async function loadVolumeFromAuthenticatedContent(fileId: string): Promise<NiftiVolume> {
  const response = await apiClient.get<ArrayBuffer>(`/files/${fileId}/content`, { responseType: "arraybuffer" });
  return loadNiftiVolumeFromArrayBuffer(response.data);
}
