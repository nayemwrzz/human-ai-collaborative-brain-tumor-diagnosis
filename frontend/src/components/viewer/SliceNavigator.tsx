interface SliceNavigatorProps {
  currentSlice: number;
  sliceIndices: number[];
  onSliceChange: (slice: number) => void;
}

export function SliceNavigator({ currentSlice, sliceIndices, onSliceChange }: SliceNavigatorProps) {
  const currentIndex = Math.max(0, sliceIndices.indexOf(currentSlice));
  const firstSlice = sliceIndices[0] ?? 0;
  const lastSlice = sliceIndices[sliceIndices.length - 1] ?? 0;

  return (
    <div className="border-t border-slate-800 bg-slate-950 px-4 py-3 text-slate-200">
      <div className="flex flex-wrap items-center gap-3">
        <button
          className="rounded-md border border-slate-700 px-3 py-2 text-sm font-semibold hover:bg-slate-800 disabled:opacity-40"
          onClick={() => onSliceChange(sliceIndices[Math.max(0, currentIndex - 1)] ?? firstSlice)}
          disabled={currentIndex <= 0}
          type="button"
        >
          Previous
        </button>
        <input
          className="min-w-48 flex-1 accent-clinical-teal"
          type="range"
          min={0}
          max={Math.max(sliceIndices.length - 1, 0)}
          value={currentIndex}
          onChange={(event) => onSliceChange(sliceIndices[Number(event.target.value)] ?? firstSlice)}
        />
        <button
          className="rounded-md border border-slate-700 px-3 py-2 text-sm font-semibold hover:bg-slate-800 disabled:opacity-40"
          onClick={() => onSliceChange(sliceIndices[Math.min(sliceIndices.length - 1, currentIndex + 1)] ?? lastSlice)}
          disabled={currentIndex >= sliceIndices.length - 1}
          type="button"
        >
          Next
        </button>
      </div>
      <p className="mt-2 text-xs text-slate-400">Selected annotation slices: {sliceIndices.join(", ")}</p>
    </div>
  );
}
