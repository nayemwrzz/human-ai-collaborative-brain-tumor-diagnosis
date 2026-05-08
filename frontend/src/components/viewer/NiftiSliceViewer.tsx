import {
  forwardRef,
  useEffect,
  useImperativeHandle,
  useMemo,
  useRef,
  useState,
  type PointerEvent,
  type WheelEvent,
} from "react";
import { Hand, Minus, Plus, Redo2, ScanSearch, Undo2 } from "lucide-react";

import type { SegmentationTool } from "../../types/annotation";
import type { CaseFile, Modality } from "../../types/assignment";
import { useViewportTransform } from "../../hooks/useViewportTransform";
import { applyStroke, type ImagePoint } from "../../utils/drawingUtils";
import { loadNiftiVolumeFromArrayBuffer, loadNiftiVolumeFromUrl, voxelIndex, type NiftiVolume } from "../../utils/niftiUtils";
import {
  createEmptyMask,
  hasSegmentedVoxels,
  sliceCopy,
  writeSlice,
  type MaskShape,
} from "../../utils/segmentationMaskUtils";
import { SegmentationCanvasOverlay } from "./SegmentationCanvasOverlay";
import { SliceGrid } from "./SliceGrid";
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
  initialMaskSource?: "ai" | "draft" | "final" | null;
  sliceStart: number;
  sliceEnd: number;
  sliceIndices?: number[];
  activeModality: Modality;
  activeTool: SegmentationTool;
  brushSize: number;
  overlayOpacity: number;
  readOnly?: boolean;
  onToolChange: (tool: SegmentationTool) => void;
  onBrushSizeChange: (value: number) => void;
  onStrokeComplete: (tool: SegmentationTool) => void;
  onMaskChanged: (hasMask: boolean) => void;
  onSliceInfoChange: (info: SliceInfo) => void;
  onSliceNavigation: () => void;
  onUndoRequest: () => void;
  onRedoRequest: () => void;
}

export const NiftiSliceViewer = forwardRef<NiftiSliceViewerHandle, NiftiSliceViewerProps>(
  function NiftiSliceViewer(
    {
      files,
      initialMaskDownloadUrl,
      initialMaskFileId,
      initialMaskSource = null,
      sliceStart,
      sliceEnd,
      sliceIndices,
      activeModality,
      activeTool,
      brushSize,
      overlayOpacity,
      readOnly = false,
      onToolChange,
      onBrushSizeChange,
      onStrokeComplete,
      onMaskChanged,
      onSliceInfoChange,
      onSliceNavigation,
      onUndoRequest,
      onRedoRequest,
    },
    ref,
  ) {
    const imageCanvasRef = useRef<HTMLCanvasElement | null>(null);
    const overlayCanvasRef = useRef<HTMLCanvasElement | null>(null);
    const maskRef = useRef<Uint8Array | null>(null);
    const shapeRef = useRef<MaskShape | null>(null);
    const strokeBeforeRef = useRef<Uint8Array | null>(null);
    const previousStrokePointRef = useRef<ImagePoint | null>(null);
    const panStartRef = useRef<{ x: number; y: number } | null>(null);
    const repaintTimersRef = useRef<number[]>([]);
    const currentSliceRef = useRef(0);
    const previousVolumeSourceKeyRef = useRef<string | null>(null);
    const undoRef = useRef<HistoryEntry[]>([]);
    const redoRef = useRef<HistoryEntry[]>([]);
    const [volumes, setVolumes] = useState<Partial<Record<Modality, NiftiVolume>>>({});
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [currentSlice, setCurrentSlice] = useState(0);
    const [isDrawing, setIsDrawing] = useState(false);
    const [isPanning, setIsPanning] = useState(false);
    const [isSpacePanning, setIsSpacePanning] = useState(false);
    const [brushPreviewPoint, setBrushPreviewPoint] = useState<ImagePoint | null>(null);
    const [revision, setRevision] = useState(0);
    const [editedSlices, setEditedSlices] = useState<Set<number>>(new Set());
    const [showSliceGrid, setShowSliceGrid] = useState(true);

    const flairFile = useMemo(() => files.find((file) => file.modality === "FLAIR"), [files]);
    const activeVolume = volumes[activeModality];
    const viewport = useViewportTransform({
      imageWidth: activeVolume?.width ?? 0,
      imageHeight: activeVolume?.height ?? 0,
    });
    const configuredSlices = useMemo(
      () => (sliceIndices?.length ? [...new Set(sliceIndices)].sort((a, b) => a - b) : Array.from({ length: Math.max(0, sliceEnd - sliceStart + 1) }, (_, index) => sliceStart + index)),
      [sliceIndices, sliceStart, sliceEnd],
    );
    const configuredSliceKey = configuredSlices.join(",");
    const volumeSourceKey = useMemo(
      () =>
        files
          .map((file) => `${file.modality ?? "UNKNOWN"}:${file.fileId}:${file.objectKey ?? ""}`)
          .sort()
          .join("|"),
      [files],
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
        markSliceEdited(currentSlice);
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
        setEditedSlices(new Set());
        setRevision((value) => value + 1);
        onMaskChanged(false);
        return true;
      },
    }));

    useEffect(() => {
      currentSliceRef.current = currentSlice;
    }, [currentSlice]);

    useEffect(() => {
      let cancelled = false;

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
          const source = loaded.FLAIR ?? loaded.T1CE;
          if (source) {
            const safeSlices = configuredSlices.filter((slice) => slice >= 0 && slice < source.depth);
            if (safeSlices.length === 0) {
              throw new Error("Configured annotation slices are outside this MRI volume.");
            }
            const shape = { width: source.width, height: source.height, depth: safeSlices.length };
            const initialMask = await loadInitialMask(shape, safeSlices, initialMaskDownloadUrl, initialMaskFileId);
            if (cancelled) {
              return;
            }
            const isSameVolume = previousVolumeSourceKeyRef.current === volumeSourceKey;
            const previousSlice = currentSliceRef.current;
            const nextSlice = isSameVolume && safeSlices.includes(previousSlice) ? previousSlice : safeSlices[0];

            setVolumes(loaded);
            shapeRef.current = shape;
            maskRef.current = initialMask;
            setEditedSlices(initialMaskSource === "draft" ? slicesWithMask(maskRef.current, shape, safeSlices) : new Set());
            previousVolumeSourceKeyRef.current = volumeSourceKey;
            currentSliceRef.current = nextSlice;
            setCurrentSlice(nextSlice);
            onSliceInfoChange({ currentSlice: nextSlice, totalSlices: shape.depth });
            onMaskChanged(hasSegmentedVoxels(maskRef.current));
          }
        } catch (err) {
          if (!cancelled) {
            setError(err instanceof Error ? err.message : "Could not load NIfTI volume");
          }
        } finally {
          if (!cancelled) {
            setLoading(false);
          }
        }
      };
      void load();
      return () => {
        cancelled = true;
      };
    }, [configuredSliceKey, initialMaskDownloadUrl, initialMaskFileId, initialMaskSource, onMaskChanged, onSliceInfoChange, volumeSourceKey]);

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
      if (!activeVolume) {
        return;
      }

      const repaintOnce = () => {
        if (document.visibilityState === "hidden") {
          return;
        }
        drawImageSlice();
        drawMaskOverlay();
      };

      const repaintBurst = () => {
        repaintTimersRef.current.forEach((timerId) => window.clearTimeout(timerId));
        repaintTimersRef.current = [];
        const delays = [0, 16, 50, 120, 250, 500, 900];
        for (const delay of delays) {
          const timerId = window.setTimeout(() => {
            requestAnimationFrame(repaintOnce);
          }, delay);
          repaintTimersRef.current.push(timerId);
        }
      };

      const repaintAfterBrowserRestore = () => {
        if (document.visibilityState !== "hidden") {
          repaintBurst();
        }
      };

      const watchdogId = window.setInterval(() => {
        if (!showSliceGrid) {
          repaintOnce();
        }
      }, 1000);

      document.addEventListener("visibilitychange", repaintAfterBrowserRestore);
      window.addEventListener("focus", repaintAfterBrowserRestore);
      window.addEventListener("focusin", repaintAfterBrowserRestore);
      window.addEventListener("pageshow", repaintAfterBrowserRestore);
      repaintBurst();

      return () => {
        window.clearInterval(watchdogId);
        repaintTimersRef.current.forEach((timerId) => window.clearTimeout(timerId));
        repaintTimersRef.current = [];
        document.removeEventListener("visibilitychange", repaintAfterBrowserRestore);
        window.removeEventListener("focus", repaintAfterBrowserRestore);
        window.removeEventListener("focusin", repaintAfterBrowserRestore);
        window.removeEventListener("pageshow", repaintAfterBrowserRestore);
      };
    }, [activeVolume, currentSlice, revision, overlayOpacity, showSliceGrid]);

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
      const sliceNumber = configuredSlices[entry.z] ?? configuredSlices[0] ?? 0;
      currentSliceRef.current = sliceNumber;
      setCurrentSlice(sliceNumber);
      markSliceEdited(sliceNumber);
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

    function pointerToVoxel(event: PointerEvent<HTMLElement>): ImagePoint | null {
      const shape = shapeRef.current;
      if (!shape) {
        return null;
      }
      const point = viewport.screenToImagePoint(event.clientX, event.clientY);
      if (!point || point.x < 0 || point.y < 0 || point.x >= shape.width || point.y >= shape.height) {
        return null;
      }
      return {
        x: shape.width - point.x,
        y: point.y,
      };
    }

    function drawAtPoint(point: ImagePoint): void {
      const mask = maskRef.current;
      const shape = shapeRef.current;
      if (readOnly || !mask || !shape || activeTool === "HAND") {
        return;
      }
      const labelValue: 0 | 1 = activeTool === "ERASER" ? 0 : 1;
      const radius = effectiveBrushRadius(brushSize);
      previousStrokePointRef.current = applyStroke(
        mask,
        shape,
        localSliceIndex(currentSlice),
        previousStrokePointRef.current,
        point,
        radius,
        labelValue,
      );
      drawMaskOverlay();
    }

    function drawAtPointer(event: PointerEvent<HTMLElement>): void {
      const point = pointerToVoxel(event);
      if (!point) {
        return;
      }
      setBrushPreviewPoint(point);
      drawAtPoint(point);
    }

    function handlePointerDown(event: PointerEvent<HTMLCanvasElement>): void {
      const mask = maskRef.current;
      const shape = shapeRef.current;
      const effectiveTool = isSpacePanning ? "HAND" : activeTool;
      if (!mask || !shape) {
        return;
      }
      if (readOnly && effectiveTool !== "HAND") {
        return;
      }
      event.currentTarget.setPointerCapture(event.pointerId);
      if (effectiveTool === "HAND") {
        panStartRef.current = { x: event.clientX, y: event.clientY };
        setIsPanning(true);
        return;
      }
      const point = pointerToVoxel(event);
      if (!point) {
        return;
      }
      strokeBeforeRef.current = sliceCopy(mask, shape, localSliceIndex(currentSlice));
      previousStrokePointRef.current = null;
      setIsDrawing(true);
      setBrushPreviewPoint(point);
      drawAtPoint(point);
    }

    function handlePointerMove(event: PointerEvent<HTMLCanvasElement>): void {
      const point = pointerToVoxel(event);
      setBrushPreviewPoint(point);
      if (isPanning && panStartRef.current) {
        const dx = event.clientX - panStartRef.current.x;
        const dy = event.clientY - panStartRef.current.y;
        panStartRef.current = { x: event.clientX, y: event.clientY };
        viewport.panBy(dx, dy);
        return;
      }
      if (isDrawing) {
        drawAtPointer(event);
      }
    }

    function completeStroke(): void {
      const mask = maskRef.current;
      const shape = shapeRef.current;
      const before = strokeBeforeRef.current;
      if (isPanning) {
        panStartRef.current = null;
        setIsPanning(false);
      }
      if (!isDrawing || !mask || !shape || !before) {
        setIsDrawing(false);
        previousStrokePointRef.current = null;
        return;
      }
      const localSlice = localSliceIndex(currentSlice);
      const after = sliceCopy(mask, shape, localSlice);
      if (!slicesEqual(before, after)) {
        undoRef.current.push({ z: localSlice, before, after });
        redoRef.current = [];
        markSliceEdited(currentSlice);
        onMaskChanged(hasSegmentedVoxels(mask));
        onStrokeComplete(activeTool);
      }
      strokeBeforeRef.current = null;
      previousStrokePointRef.current = null;
      setIsDrawing(false);
      setRevision((value) => value + 1);
    }

    function handleSliceChange(slice: number): void {
      const target = configuredSlices.includes(slice) ? slice : configuredSlices[0];
      if (target !== undefined && target !== currentSlice) {
        currentSliceRef.current = target;
        setCurrentSlice(target);
        onSliceNavigation();
      }
    }

    function handleGridSliceSelect(slice: number): void {
      handleSliceChange(slice);
      setShowSliceGrid(false);
    }

    function handleWheel(event: WheelEvent<HTMLDivElement>): void {
      if (!activeVolume) {
        return;
      }
      event.preventDefault();
      if (event.shiftKey) {
        viewport.panBy(-normalizeWheelDelta(event), 0);
        return;
      }
      // Trackpad pinch gestures in Chromium are delivered as ctrl/meta wheel events.
      // TODO: add explicit two-touch PointerEvent pinch handling for touchscreens.
      viewport.zoomByAtPoint(event.clientX, event.clientY, wheelZoomFactor(event));
    }

    function goToRelativeSlice(delta: number): void {
      const index = configuredSlices.indexOf(currentSlice);
      const next = configuredSlices[index + delta];
      if (next !== undefined) {
        handleSliceChange(next);
      }
    }

    function markSliceEdited(slice: number): void {
      setEditedSlices((current) => {
        const next = new Set(current);
        next.add(slice);
        return next;
      });
    }

    useEffect(() => {
      function handleKeyDown(event: KeyboardEvent): void {
        if (isTypingTarget(event.target)) {
          return;
        }
        const hasCommandModifier = event.ctrlKey || event.metaKey;
        const key = event.key.toLowerCase();

        if (event.code === "Space") {
          event.preventDefault();
          setIsSpacePanning(true);
          return;
        }

        if (hasCommandModifier) {
          if (key === "z" && event.shiftKey) {
            event.preventDefault();
            onRedoRequest();
            return;
          }
          if (key === "z") {
            event.preventDefault();
            onUndoRequest();
            return;
          }
          if (key === "y") {
            event.preventDefault();
            onRedoRequest();
            return;
          }
          if (key === "+" || key === "=") {
            event.preventDefault();
            viewport.zoomByCenter(1.25);
            return;
          }
          if (key === "-" || key === "_") {
            event.preventDefault();
            viewport.zoomByCenter(0.8);
            return;
          }
          if (key === "0") {
            event.preventDefault();
            viewport.fitToScreen();
            return;
          }
          if (key === "1") {
            event.preventDefault();
            viewport.setOneToOne();
            return;
          }
        }

        if (key === "arrowleft") {
          event.preventDefault();
          goToRelativeSlice(-1);
          return;
        }
        if (key === "arrowright") {
          event.preventDefault();
          goToRelativeSlice(1);
          return;
        }
        if (!readOnly && key === "[") {
          event.preventDefault();
          onBrushSizeChange(Math.max(0, brushSize - 1));
          return;
        }
        if (!readOnly && key === "]") {
          event.preventDefault();
          onBrushSizeChange(Math.min(10, brushSize + 1));
          return;
        }
        if (!readOnly && key === "b") {
          onToolChange("BRUSH");
          return;
        }
        if (!readOnly && key === "e") {
          onToolChange("ERASER");
          return;
        }
        if (key === "h") {
          onToolChange("HAND");
        }
      }

      function handleKeyUp(event: KeyboardEvent): void {
        if (event.code === "Space") {
          setIsSpacePanning(false);
        }
      }

      window.addEventListener("keydown", handleKeyDown);
      window.addEventListener("keyup", handleKeyUp);
      return () => {
        window.removeEventListener("keydown", handleKeyDown);
        window.removeEventListener("keyup", handleKeyUp);
      };
    }, [
      brushSize,
      currentSlice,
      configuredSlices,
      onBrushSizeChange,
      onRedoRequest,
      onToolChange,
      onUndoRequest,
      readOnly,
      viewport,
    ]);

    const effectiveTool: SegmentationTool = isSpacePanning ? "HAND" : activeTool;
    const isBrushPreviewVisible = !readOnly && brushPreviewPoint && (effectiveTool === "BRUSH" || effectiveTool === "ERASER");
    const previewRadius = effectiveBrushRadius(brushSize);
    const previewScreenPoint =
      brushPreviewPoint && shapeRef.current
        ? viewport.imageToScreenPoint(shapeRef.current.width - brushPreviewPoint.x, brushPreviewPoint.y)
        : null;
    const cursorClass = readOnly
      ? "cursor-not-allowed"
      : effectiveTool === "HAND"
        ? isPanning
          ? "cursor-grabbing"
          : "cursor-grab"
        : "cursor-none";

    return (
      <div className="flex h-full min-h-0 flex-col overflow-hidden bg-slate-950">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-4 py-3 text-sm text-slate-200">
          <div>
            <span>{activeModality} volume</span>
            {readOnly && <span className="ml-3 rounded bg-slate-800 px-2 py-1 text-xs uppercase tracking-wide text-slate-300">Read-only</span>}
            {initialMaskSource === "ai" && <span className="ml-2 rounded bg-cyan-950 px-2 py-1 text-xs uppercase tracking-wide text-cyan-200">AI-assisted</span>}
          </div>
          <div className="flex items-center gap-2">
            {!showSliceGrid && (
              <>
                <button
                  className="rounded-md border border-clinical-teal px-3 py-2 text-xs font-semibold text-clinical-teal hover:bg-slate-800"
                  type="button"
                  onClick={() => setShowSliceGrid(true)}
                  title="Show all selected slices"
                >
                  All images
                </button>
                <button
                  className="rounded-md border border-slate-700 p-2 hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-45"
                  type="button"
                  onClick={onUndoRequest}
                  disabled={readOnly}
                  title="Undo"
                >
                  <Undo2 className="h-4 w-4" />
                </button>
                <button
                  className="rounded-md border border-slate-700 p-2 hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-45"
                  type="button"
                  onClick={onRedoRequest}
                  disabled={readOnly}
                  title="Redo"
                >
                  <Redo2 className="h-4 w-4" />
                </button>
              </>
            )}
            <button className="rounded-md border border-slate-700 px-3 py-2 text-xs font-semibold hover:bg-slate-800" type="button" onClick={viewport.fitToScreen} title="Fit to screen">
              Fit
            </button>
            <button className="rounded-md border border-slate-700 px-3 py-2 text-xs font-semibold hover:bg-slate-800" type="button" onClick={viewport.setOneToOne} title="100% zoom">
              100%
            </button>
            <button className="rounded-md border border-slate-700 p-2 hover:bg-slate-800 disabled:opacity-50" type="button" onClick={() => viewport.zoomByCenter(0.8)} disabled={viewport.transform.scale <= viewport.minScale} title="Zoom out">
              <Minus className="h-4 w-4" />
            </button>
            <span className="min-w-14 text-center font-mono text-xs text-slate-300">{Math.round(viewport.transform.scale * 100)}%</span>
            <button className="rounded-md border border-slate-700 p-2 hover:bg-slate-800 disabled:opacity-50" type="button" onClick={() => viewport.zoomByCenter(1.25)} disabled={viewport.transform.scale >= viewport.maxScale} title="Zoom in">
              <Plus className="h-4 w-4" />
            </button>
          </div>
        </div>
        {showSliceGrid && (
          <SliceGrid
            volume={activeVolume ?? null}
            mask={maskRef.current}
            shape={shapeRef.current}
            sliceIndices={configuredSlices}
            currentSlice={currentSlice}
            overlayOpacity={overlayOpacity}
            editedSlices={editedSlices}
            initialMaskSource={initialMaskSource}
            readOnly={readOnly}
            revision={revision}
            onSelectSlice={handleGridSliceSelect}
          />
        )}
        {!showSliceGrid && (
          <>
            <div
              ref={viewport.viewportRef}
              className="relative flex flex-1 touch-none items-center justify-center overflow-hidden bg-slate-950 p-4"
              onWheel={handleWheel}
            >
              {loading && <div className="text-sm text-slate-300">Loading NIfTI volume...</div>}
              {error && <div className="max-w-md rounded-md border border-red-800 bg-red-950 p-4 text-sm text-red-100">{error}</div>}
              {!loading && !error && activeVolume && (
                <div
                  className="absolute left-0 top-0 shrink-0 will-change-transform"
                  style={{
                    width: `${activeVolume.width}px`,
                    height: `${activeVolume.height}px`,
                    transform: `translate(${viewport.transform.translateX}px, ${viewport.transform.translateY}px) scale(${viewport.transform.scale})`,
                    transformOrigin: "0 0",
                  }}
                >
                  <canvas
                    ref={imageCanvasRef}
                    className="absolute inset-0 h-full w-full scale-x-[-1] rounded-md border border-slate-800 bg-black [image-rendering:pixelated]"
                  />
                  <SegmentationCanvasOverlay
                    ref={overlayCanvasRef}
                    className={`absolute inset-0 h-full w-full scale-x-[-1] rounded-md ${cursorClass}`}
                    onPointerDown={handlePointerDown}
                    onPointerMove={handlePointerMove}
                    onPointerUp={(event) => {
                      event.currentTarget.releasePointerCapture?.(event.pointerId);
                      completeStroke();
                    }}
                    onPointerCancel={(event) => {
                      event.currentTarget.releasePointerCapture?.(event.pointerId);
                      completeStroke();
                    }}
                    onPointerLeave={(event) => {
                      setBrushPreviewPoint(null);
                      completeStroke();
                      event.currentTarget.releasePointerCapture?.(event.pointerId);
                    }}
                  />
                </div>
              )}
              {activeVolume && isBrushPreviewVisible && previewScreenPoint && (
                <div
                  className="pointer-events-none absolute rounded-full border-2 border-white shadow-[0_0_0_1px_rgba(15,23,42,0.85)]"
                  style={{
                    width: `${previewRadius * 2 * viewport.transform.scale}px`,
                    height: `${previewRadius * 2 * viewport.transform.scale}px`,
                    left: `${previewScreenPoint.x - previewRadius * viewport.transform.scale}px`,
                    top: `${previewScreenPoint.y - previewRadius * viewport.transform.scale}px`,
                  }}
                />
              )}
              {activeVolume && (
                <div className="pointer-events-none absolute bottom-4 left-4 flex items-center gap-2 rounded-md bg-slate-900/85 px-3 py-2 text-xs text-slate-200 ring-1 ring-slate-700">
                  <ScanSearch className="h-4 w-4" />
                  <span>Slice {currentSlice}</span>
                  <span>{activeModality}</span>
                  <span>{Math.round(viewport.transform.scale * 100)}%</span>
                  {effectiveTool === "HAND" && <Hand className="h-4 w-4" />}
                </div>
              )}
            </div>
            <SliceNavigator currentSlice={currentSlice} sliceIndices={configuredSlices} onSliceChange={handleSliceChange} />
          </>
        )}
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

function slicesWithMask(mask: Uint8Array, shape: MaskShape, sliceIndices: number[]): Set<number> {
  const edited = new Set<number>();
  for (let z = 0; z < shape.depth; z += 1) {
    const start = z * shape.width * shape.height;
    const end = start + shape.width * shape.height;
    for (let index = start; index < end; index += 1) {
      if (mask[index] > 0) {
        const sliceNumber = sliceIndices[z];
        if (sliceNumber !== undefined) {
          edited.add(sliceNumber);
        }
        break;
      }
    }
  }
  return edited;
}

function slicesEqual(left: Uint8Array, right: Uint8Array): boolean {
  if (left.length !== right.length) {
    return false;
  }
  for (let index = 0; index < left.length; index += 1) {
    if (left[index] !== right[index]) {
      return false;
    }
  }
  return true;
}

function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) {
    return false;
  }
  const tagName = target.tagName.toLowerCase();
  return tagName === "input" || tagName === "textarea" || tagName === "select" || target.isContentEditable;
}

function effectiveBrushRadius(brushSize: number): number {
  const safeBrushSize = Math.max(0, Math.min(10, brushSize));
  return Math.max(0.5, safeBrushSize);
}

function normalizeWheelDelta(event: WheelEvent<HTMLDivElement>): number {
  if (event.deltaMode === WheelEvent.DOM_DELTA_LINE) {
    return event.deltaY * 16;
  }
  if (event.deltaMode === WheelEvent.DOM_DELTA_PAGE) {
    return event.deltaY * window.innerHeight;
  }
  return event.deltaY;
}

function wheelZoomFactor(event: WheelEvent<HTMLDivElement>): number {
  const normalizedDelta = Math.max(-240, Math.min(240, normalizeWheelDelta(event)));
  return Math.pow(1.1, -normalizedDelta / 100);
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
