import { Brush, Eraser, PenLine, RotateCcw, RotateCw, Trash2 } from "lucide-react";

import { Button } from "../ui/Button";
import type { Modality } from "../../types/assignment";
import type { SegmentationTool } from "../../types/annotation";

interface SegmentationToolbarProps {
  availableModalities: Modality[];
  activeModality: Modality;
  activeTool: SegmentationTool;
  brushSize: number;
  maskOpacity: number;
  onModalityChange: (modality: Modality) => void;
  onToolChange: (tool: SegmentationTool) => void;
  onBrushSizeChange: (value: number) => void;
  onMaskOpacityChange: (value: number) => void;
  onUndo: () => void;
  onRedo: () => void;
  onClearMask: () => void;
  onClearFullMask: () => void;
  disabled?: boolean;
}

const tools: Array<{ value: SegmentationTool; label: string; icon: typeof Brush }> = [
  { value: "BRUSH", label: "Brush", icon: Brush },
  { value: "ERASER", label: "Eraser", icon: Eraser },
  { value: "PEN", label: "Pen", icon: PenLine },
];

export function SegmentationToolbar({
  availableModalities,
  activeModality,
  activeTool,
  brushSize,
  maskOpacity,
  onModalityChange,
  onToolChange,
  onBrushSizeChange,
  onMaskOpacityChange,
  onUndo,
  onRedo,
  onClearMask,
  onClearFullMask,
  disabled = false,
}: SegmentationToolbarProps) {
  return (
    <div className="w-full bg-white p-4">
      <section className="space-y-3">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-clinical-muted">Modalities</h2>
        <div className="grid grid-cols-2 gap-2 lg:grid-cols-1">
          {availableModalities.map((modality) => (
            <Button
              key={modality}
              variant={modality === activeModality ? "primary" : "secondary"}
              onClick={() => onModalityChange(modality)}
            >
              {modality}
            </Button>
          ))}
        </div>
      </section>

      <section className="mt-6 space-y-3">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-clinical-muted">Tools</h2>
        <div className="grid grid-cols-3 gap-2 lg:grid-cols-1">
          {tools.map((tool) => {
            const Icon = tool.icon;
            return (
              <Button
                key={tool.value}
                variant={tool.value === activeTool ? "primary" : "secondary"}
                onClick={() => onToolChange(tool.value)}
                disabled={disabled}
                title={tool.label}
              >
                <Icon className="h-4 w-4" />
                {tool.label}
              </Button>
            );
          })}
        </div>
      </section>

      <section className="mt-6 space-y-4">
        <label className="block text-sm font-semibold text-clinical-ink">
          Brush size
          <input
            className="mt-2 w-full accent-clinical-blue"
            type="range"
            min={2}
            max={60}
            value={brushSize}
            disabled={disabled}
            onChange={(event) => onBrushSizeChange(Number(event.target.value))}
          />
          <span className="text-sm font-normal text-clinical-muted">{brushSize}px</span>
        </label>
        <label className="block text-sm font-semibold text-clinical-ink">
          Overlay opacity
          <input
            className="mt-2 w-full accent-clinical-teal"
            type="range"
            min={0.1}
            max={1}
            step={0.05}
            value={maskOpacity}
            onChange={(event) => onMaskOpacityChange(Number(event.target.value))}
          />
          <span className="text-sm font-normal text-clinical-muted">{Math.round(maskOpacity * 100)}%</span>
        </label>
      </section>

      <section className="mt-6 grid grid-cols-3 gap-2">
        <Button variant="secondary" onClick={onUndo} title="Undo" disabled={disabled}>
          <RotateCcw className="h-4 w-4" />
        </Button>
        <Button variant="secondary" onClick={onRedo} title="Redo" disabled={disabled}>
          <RotateCw className="h-4 w-4" />
        </Button>
        <Button variant="danger" onClick={onClearMask} title="Clear current slice mask" disabled={disabled}>
          <Trash2 className="h-4 w-4" />
        </Button>
      </section>

      <section className="mt-4">
        <Button className="w-full" variant="danger" onClick={onClearFullMask} disabled={disabled}>
          Clear full mask
        </Button>
      </section>
    </div>
  );
}
