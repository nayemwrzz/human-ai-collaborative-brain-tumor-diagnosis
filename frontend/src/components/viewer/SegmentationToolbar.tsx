import { Brush, Eraser, Hand } from "lucide-react";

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
  disabled?: boolean;
}

const tools: Array<{ value: SegmentationTool; label: string; icon: typeof Brush }> = [
  { value: "BRUSH", label: "Brush", icon: Brush },
  { value: "ERASER", label: "Eraser", icon: Eraser },
  { value: "HAND", label: "Hand", icon: Hand },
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
            const isEditingTool = tool.value !== "HAND";
            return (
              <Button
                key={tool.value}
                variant={tool.value === activeTool ? "primary" : "secondary"}
                onClick={() => onToolChange(tool.value)}
                disabled={disabled && isEditingTool}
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
            min={0}
            max={10}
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

    </div>
  );
}
