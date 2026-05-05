import type { InteractionCounts, SegmentationTool } from "../types/annotation";
import type { Modality } from "../types/assignment";

export interface AnnotationState {
  activeModality: Modality;
  activeTool: SegmentationTool;
  brushSize: number;
  maskOpacity: number;
  maskExists: boolean;
  segmentationObjectKey: string | null;
  selectedTumorTypeId: number | null;
  selectedWhoGradeId: number | null;
  notes: string;
  interactionCounts: InteractionCounts;
}

export const initialInteractionCounts: InteractionCounts = {
  brushDrawCount: 0,
  eraseCount: 0,
  undoCount: 0,
  redoCount: 0,
  saveCount: 0,
  sliceNavigationCount: 0,
};

export const initialAnnotationState: AnnotationState = {
  activeModality: "FLAIR",
  activeTool: "BRUSH",
  brushSize: 18,
  maskOpacity: 0.55,
  maskExists: false,
  segmentationObjectKey: null,
  selectedTumorTypeId: null,
  selectedWhoGradeId: null,
  notes: "",
  interactionCounts: initialInteractionCounts,
};
