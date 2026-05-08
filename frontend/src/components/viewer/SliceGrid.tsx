import { useEffect, useRef, useState } from "react";

import { voxelIndex, type NiftiVolume } from "../../utils/niftiUtils";
import type { MaskShape } from "../../utils/segmentationMaskUtils";

type InitialMaskSource = "ai" | "draft" | "final" | null;

interface SliceGridProps {
  volume: NiftiVolume | null;
  mask: Uint8Array | null;
  shape: MaskShape | null;
  sliceIndices: number[];
  currentSlice: number;
  overlayOpacity: number;
  editedSlices: Set<number>;
  initialMaskSource?: InitialMaskSource;
  readOnly?: boolean;
  revision: number;
  onSelectSlice: (slice: number) => void;
}

export function SliceGrid({
  volume,
  mask,
  shape,
  sliceIndices,
  currentSlice,
  overlayOpacity,
  editedSlices,
  initialMaskSource = null,
  readOnly = false,
  revision,
  onSelectSlice,
}: SliceGridProps) {
  const [restoreRevision, setRestoreRevision] = useState(0);

  useEffect(() => {
    const repaintAfterBrowserRestore = () => {
      if (document.visibilityState === "hidden") {
        return;
      }
      requestAnimationFrame(() => {
        setRestoreRevision((value) => value + 1);
      });
    };

    document.addEventListener("visibilitychange", repaintAfterBrowserRestore);
    window.addEventListener("focus", repaintAfterBrowserRestore);
    window.addEventListener("pageshow", repaintAfterBrowserRestore);
    return () => {
      document.removeEventListener("visibilitychange", repaintAfterBrowserRestore);
      window.removeEventListener("focus", repaintAfterBrowserRestore);
      window.removeEventListener("pageshow", repaintAfterBrowserRestore);
    };
  }, []);

  if (!volume || !shape || !sliceIndices.length) {
    return null;
  }

  return (
    <section className="border-b border-slate-800 bg-slate-950 px-4 py-4">
      <div className="mb-3 flex items-center justify-between gap-3 text-sm">
        <div>
          <p className="font-semibold text-slate-100">Selected slices</p>
          <p className="text-xs text-slate-400">Click a slice to inspect and edit it in the main viewer.</p>
        </div>
        <p className="text-xs text-slate-400">{sliceIndices.length} slices</p>
      </div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {sliceIndices.map((slice, localIndex) => (
          <SliceThumbnail
            key={slice}
            volume={volume}
            mask={mask}
            shape={shape}
            slice={slice}
            localIndex={localIndex}
            active={slice === currentSlice}
            overlayOpacity={overlayOpacity}
            edited={editedSlices.has(slice)}
            initialMaskSource={initialMaskSource}
            readOnly={readOnly}
            revision={revision + restoreRevision}
            onClick={() => onSelectSlice(slice)}
          />
        ))}
      </div>
    </section>
  );
}

interface SliceThumbnailProps {
  volume: NiftiVolume;
  mask: Uint8Array | null;
  shape: MaskShape;
  slice: number;
  localIndex: number;
  active: boolean;
  overlayOpacity: number;
  edited: boolean;
  initialMaskSource: InitialMaskSource;
  readOnly: boolean;
  revision: number;
  onClick: () => void;
}

function SliceThumbnail({
  volume,
  mask,
  shape,
  slice,
  localIndex,
  active,
  overlayOpacity,
  edited,
  initialMaskSource,
  readOnly,
  revision,
  onClick,
}: SliceThumbnailProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const hasMask = Boolean(mask && sliceHasMask(mask, shape, localIndex));
  const badge = badgeForSlice({ hasMask, edited, initialMaskSource, readOnly });

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) {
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
        const value = volume.data[voxelIndex(volume, x, y, slice)];
        const gray = Math.max(0, Math.min(255, Math.round(((value - volume.min) / range) * 255)));
        const offset = (y * volume.width + x) * 4;
        image.data[offset] = gray;
        image.data[offset + 1] = gray;
        image.data[offset + 2] = gray;
        image.data[offset + 3] = 255;

        const maskValue = mask?.[voxelIndex(shape, x, y, localIndex)] ?? 0;
        if (maskValue > 0) {
          image.data[offset] = Math.round(gray * 0.45 + 20 * 0.55);
          image.data[offset + 1] = Math.round(gray * (1 - overlayOpacity) + 184 * overlayOpacity);
          image.data[offset + 2] = Math.round(gray * (1 - overlayOpacity) + 166 * overlayOpacity);
        }
      }
    }
    context.putImageData(image, 0, 0);
  }, [volume, mask, shape, slice, localIndex, overlayOpacity, revision]);

  return (
    <button
      type="button"
      onClick={onClick}
      className={`group overflow-hidden rounded-md border bg-slate-900 text-left transition ${
        active ? "border-clinical-teal ring-2 ring-clinical-teal" : "border-slate-800 hover:border-slate-500"
      }`}
    >
      <div className="relative aspect-square bg-black">
        <canvas ref={canvasRef} className="h-full w-full scale-x-[-1]" />
        <span className="absolute left-2 top-2 rounded bg-black/70 px-2 py-1 text-xs font-semibold text-white">
          Slice {slice}
        </span>
        {active && (
          <span className="absolute right-2 top-2 rounded bg-clinical-teal px-2 py-1 text-xs font-semibold text-slate-950">
            Active
          </span>
        )}
      </div>
      <div className="flex items-center justify-between gap-2 px-2 py-2 text-xs">
        <span className="font-medium text-slate-200">#{slice}</span>
        <span className={`rounded px-2 py-1 font-semibold ${badgeClassName(badge)}`}>{badge}</span>
      </div>
    </button>
  );
}

function sliceHasMask(mask: Uint8Array, shape: MaskShape, localIndex: number): boolean {
  const start = localIndex * shape.width * shape.height;
  const end = start + shape.width * shape.height;
  for (let index = start; index < end; index += 1) {
    if (mask[index] > 0) {
      return true;
    }
  }
  return false;
}

function badgeForSlice({
  hasMask,
  edited,
  initialMaskSource,
  readOnly,
}: {
  hasMask: boolean;
  edited: boolean;
  initialMaskSource: InitialMaskSource;
  readOnly: boolean;
}): string {
  if (readOnly && hasMask) {
    return "Final";
  }
  if (edited && hasMask) {
    return "Edited";
  }
  if (hasMask && initialMaskSource === "ai") {
    return "AI";
  }
  if (hasMask) {
    return initialMaskSource === "draft" ? "Edited" : "Mask";
  }
  return "Empty";
}

function badgeClassName(badge: string): string {
  if (badge === "AI") {
    return "bg-blue-500/20 text-blue-100";
  }
  if (badge === "Edited") {
    return "bg-clinical-teal/20 text-clinical-teal";
  }
  if (badge === "Final") {
    return "bg-emerald-500/20 text-emerald-100";
  }
  if (badge === "Mask") {
    return "bg-purple-500/20 text-purple-100";
  }
  return "bg-slate-800 text-slate-300";
}
