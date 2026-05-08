import { useEffect, useRef, useState, type PointerEvent } from "react";

import type { CaseFile, Modality } from "../../types/assignment";
import type { SegmentationTool } from "../../types/annotation";

interface NiftiViewerProps {
  files: CaseFile[];
  activeModality: Modality;
  activeTool: SegmentationTool;
  brushSize: number;
  maskOpacity: number;
  maskExists: boolean;
  onMaskEdited: (tool: SegmentationTool) => void;
}

export async function loadNiftiVolume(file: CaseFile): Promise<void> {
  // TODO: request a signed URL and load the .nii/.nii.gz volume into NiiVue.
  void file;
}

export async function loadSegmentationMask(segmentationObjectKey: string | null): Promise<void> {
  // TODO: load existing draft/final mask as a NIfTI overlay volume.
  void segmentationObjectKey;
}

export function NiftiViewer({
  files,
  activeModality,
  activeTool,
  brushSize,
  maskOpacity,
  maskExists,
  onMaskEdited,
}: NiftiViewerProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [isDrawing, setIsDrawing] = useState(false);
  const activeFile = files.find((file) => file.modality === activeModality);

  useEffect(() => {
    if (activeFile) {
      void loadNiftiVolume(activeFile);
    }
  }, [activeFile]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) {
      return;
    }

    const context = canvas.getContext("2d");
    if (!context) {
      return;
    }

    context.clearRect(0, 0, canvas.width, canvas.height);
    const gradient = context.createLinearGradient(0, 0, canvas.width, canvas.height);
    gradient.addColorStop(0, "#111827");
    gradient.addColorStop(0.45, "#475569");
    gradient.addColorStop(1, "#0f172a");
    context.fillStyle = gradient;
    context.fillRect(0, 0, canvas.width, canvas.height);

    context.strokeStyle = "rgba(226, 232, 240, 0.22)";
    for (let index = 0; index < 12; index += 1) {
      context.beginPath();
      context.ellipse(
        canvas.width / 2,
        canvas.height / 2,
        75 + index * 18,
        105 + index * 12,
        0,
        0,
        Math.PI * 2,
      );
      context.stroke();
    }

    if (maskExists) {
      context.fillStyle = `rgba(20, 184, 166, ${maskOpacity})`;
      context.beginPath();
      context.ellipse(canvas.width * 0.58, canvas.height * 0.46, 72, 48, -0.25, 0, Math.PI * 2);
      context.fill();
    }
  }, [activeModality, maskExists, maskOpacity]);

  function draw(event: PointerEvent<HTMLCanvasElement>): void {
    const canvas = canvasRef.current;
    const context = canvas?.getContext("2d");
    if (!canvas || !context) {
      return;
    }

    const rect = canvas.getBoundingClientRect();
    const x = ((event.clientX - rect.left) / rect.width) * canvas.width;
    const y = ((event.clientY - rect.top) / rect.height) * canvas.height;
    context.fillStyle =
      activeTool === "ERASER" ? "rgba(15, 23, 42, 0.75)" : `rgba(20, 184, 166, ${maskOpacity})`;
    context.beginPath();
    context.arc(x, y, brushSize, 0, Math.PI * 2);
    context.fill();
  }

  function handlePointerDown(event: PointerEvent<HTMLCanvasElement>): void {
    if (activeTool === "HAND") {
      return;
    }
    setIsDrawing(true);
    draw(event);
    onMaskEdited(activeTool);
  }

  function handlePointerMove(event: PointerEvent<HTMLCanvasElement>): void {
    if (!isDrawing) {
      return;
    }
    draw(event);
  }

  return (
    <div className="flex h-full min-h-[520px] flex-col bg-slate-950">
      <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3 text-sm text-slate-200">
        <span>{activeModality} volume</span>
        <span className="text-slate-400">{activeFile?.fileName ?? "No file selected"}</span>
      </div>
      <div className="relative flex flex-1 items-center justify-center p-4">
        <canvas
          ref={canvasRef}
          width={960}
          height={640}
          className="aspect-[3/2] max-h-full w-full max-w-5xl cursor-crosshair rounded-md border border-slate-800 bg-slate-900"
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={() => setIsDrawing(false)}
          onPointerLeave={() => setIsDrawing(false)}
        />
        <div className="pointer-events-none absolute bottom-6 left-6 rounded-md bg-slate-900/80 px-3 py-2 text-xs text-slate-200 ring-1 ring-slate-700">
          NiiVue integration boundary. Mock drawing creates a mask draft state.
        </div>
      </div>
    </div>
  );
}
