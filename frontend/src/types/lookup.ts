export interface TumorTypeOption {
  id: number;
  code: string;
  name: string;
  is_active: boolean;
  description?: string | null;
}

export interface WhoGradeOption {
  id: number;
  code: string;
  name: string;
  numeric_grade?: number | null;
  description?: string | null;
}

export interface ModalityOption {
  id: number;
  code: string;
  name: string;
}

export interface StudyArmOption {
  id: number;
  code: string;
  name: string;
  ai_visible: boolean;
  description?: string | null;
}

export interface AssignmentStatusOption {
  id: number;
  code: string;
  name: string;
}
