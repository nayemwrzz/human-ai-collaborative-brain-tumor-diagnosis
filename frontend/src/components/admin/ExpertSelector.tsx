import type { ExpertUser } from "../../types/admin";

interface ExpertSelectorProps {
  experts: ExpertUser[];
  value: string;
  onChange: (expertId: string) => void;
}

export function ExpertSelector({ experts, value, onChange }: ExpertSelectorProps) {
  return (
    <select
      className="h-11 w-full rounded-md border border-clinical-line px-3 outline-none focus:border-clinical-blue focus:ring-2 focus:ring-blue-100"
      value={value}
      onChange={(event) => onChange(event.target.value)}
      required
    >
      <option value="">Select expert</option>
      {experts.map((expert) => (
        <option key={expert.id} value={expert.id}>
          {expert.fullName} ({expert.role})
        </option>
      ))}
    </select>
  );
}
