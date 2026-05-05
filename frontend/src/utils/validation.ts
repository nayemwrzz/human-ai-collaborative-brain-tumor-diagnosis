export interface AnnotationValidationInput {
  maskExists: boolean;
  selectedTumorTypeId: number | null;
  selectedWhoGradeId: number | null;
}

export function validateAnnotation(input: AnnotationValidationInput): string[] {
  const errors: string[] = [];
  if (!input.maskExists) {
    errors.push("Create or save a segmentation mask before submitting.");
  }
  if (!input.selectedTumorTypeId) {
    errors.push("Select a tumor classification.");
  }
  if (!input.selectedWhoGradeId) {
    errors.push("Select a WHO grade.");
  }
  return errors;
}
