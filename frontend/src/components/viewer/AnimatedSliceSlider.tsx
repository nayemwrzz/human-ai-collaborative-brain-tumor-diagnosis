import { useMemo, useState, type PointerEvent } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";

interface AnimatedSliceSliderProps {
  selectedSlices: number[];
  activeSlice: number;
  onChangeSlice: (slice: number) => void;
  disabled?: boolean;
  readOnly?: boolean;
}

const ITEM_WIDTH = 52;
const ITEM_GAP = 10;
const ITEM_STEP = ITEM_WIDTH + ITEM_GAP;

export function AnimatedSliceSlider({
  selectedSlices,
  activeSlice,
  onChangeSlice,
  disabled = false,
}: AnimatedSliceSliderProps) {
  const activeIndex = Math.max(0, selectedSlices.indexOf(activeSlice));
  const [dragStart, setDragStart] = useState<{ x: number; activeIndex: number } | null>(null);
  const [dragOffset, setDragOffset] = useState(0);
  const canGoPrevious = activeIndex > 0;
  const canGoNext = activeIndex < selectedSlices.length - 1;

  const stripTransform = useMemo(
    () => `translateX(calc(-${ITEM_WIDTH / 2}px - ${activeIndex * ITEM_STEP}px + ${dragOffset}px))`,
    [activeIndex, dragOffset],
  );

  function selectIndex(index: number): void {
    const slice = selectedSlices[Math.max(0, Math.min(selectedSlices.length - 1, index))];
    if (slice !== undefined) {
      onChangeSlice(slice);
    }
  }

  function handlePointerDown(event: PointerEvent<HTMLDivElement>): void {
    if (disabled || selectedSlices.length <= 1) {
      return;
    }
    event.currentTarget.setPointerCapture(event.pointerId);
    setDragStart({ x: event.clientX, activeIndex });
    setDragOffset(0);
  }

  function handlePointerMove(event: PointerEvent<HTMLDivElement>): void {
    if (!dragStart) {
      return;
    }
    const rawOffset = event.clientX - dragStart.x;
    const minOffset = -(selectedSlices.length - 1 - dragStart.activeIndex) * ITEM_STEP;
    const maxOffset = dragStart.activeIndex * ITEM_STEP;
    setDragOffset(Math.max(minOffset, Math.min(maxOffset, rawOffset)));
  }

  function handlePointerEnd(event: PointerEvent<HTMLDivElement>): void {
    if (!dragStart) {
      return;
    }
    event.currentTarget.releasePointerCapture(event.pointerId);
    const targetIndex = dragStart.activeIndex - Math.round(dragOffset / ITEM_STEP);
    setDragStart(null);
    setDragOffset(0);
    if (Math.abs(dragOffset) >= 12) {
      selectIndex(targetIndex);
    }
  }

  function handleSliceButtonPointerDown(event: PointerEvent<HTMLButtonElement>): void {
    event.stopPropagation();
  }

  return (
    <div className="border-t border-slate-800 bg-slate-950 px-4 py-2 text-slate-200">
      <div className="mx-auto flex max-w-6xl items-center gap-3">
        <button
          className="inline-flex h-9 items-center gap-2 rounded-md border border-slate-700 bg-slate-900 px-3 text-xs font-semibold text-slate-200 transition hover:border-slate-500 hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-40"
          type="button"
          onClick={() => selectIndex(activeIndex - 1)}
          disabled={disabled || !canGoPrevious}
          title="Previous slice"
        >
          <ChevronLeft className="h-4 w-4" />
          <span className="hidden sm:inline">Previous</span>
        </button>

        <div className="min-w-0 flex-1">
          <div className="mb-1 flex items-center justify-between gap-3 px-1 text-xs text-slate-400">
            <span className="font-medium text-slate-300">Selected slice: {activeSlice}</span>
            <span className="font-mono">
              {activeIndex + 1}/{selectedSlices.length}
            </span>
          </div>

          <div
            className="group relative h-14 overflow-hidden rounded-md border border-slate-800 bg-slate-900/80 shadow-inner shadow-black/30"
            onPointerDown={handlePointerDown}
            onPointerMove={handlePointerMove}
            onPointerUp={handlePointerEnd}
            onPointerCancel={handlePointerEnd}
          >
            <div className="pointer-events-none absolute left-1/2 top-1/2 h-10 w-14 -translate-x-1/2 -translate-y-1/2 rounded-md border border-clinical-teal/60 bg-clinical-teal/15 shadow-[0_0_20px_rgba(20,184,166,0.18)]" />
            <div className="pointer-events-none absolute inset-y-0 left-0 w-16 bg-gradient-to-r from-slate-900 to-transparent" />
            <div className="pointer-events-none absolute inset-y-0 right-0 w-16 bg-gradient-to-l from-slate-900 to-transparent" />

            <div
              className="absolute left-1/2 top-1/2 flex -translate-y-1/2 items-center will-change-transform"
              style={{
                gap: `${ITEM_GAP}px`,
                transform: `${stripTransform} translateY(-50%)`,
                transition: dragStart ? "none" : "transform 320ms cubic-bezier(0.22, 1, 0.36, 1)",
              }}
            >
              {selectedSlices.map((slice, index) => {
                const distance = Math.abs(index - activeIndex);
                const isActive = slice === activeSlice;
                const scale = isActive ? 1.16 : Math.max(0.82, 1 - distance * 0.08);
                const opacity = isActive ? 1 : Math.max(0.38, 0.85 - distance * 0.16);

                return (
                  <button
                    key={slice}
                    className={`relative h-8 shrink-0 rounded-md border px-2 font-mono text-xs transition-[background,border-color,color,box-shadow,transform,opacity] duration-300 ${
                      isActive
                        ? "border-clinical-teal bg-clinical-teal text-slate-950 shadow-[0_0_22px_rgba(20,184,166,0.35)]"
                        : "border-slate-700 bg-slate-950/70 text-slate-300 hover:border-slate-500 hover:bg-slate-800 hover:text-white"
                    }`}
                    style={{ width: `${ITEM_WIDTH}px`, transform: `scale(${scale})`, opacity }}
                    type="button"
                    disabled={disabled}
                    onPointerDown={handleSliceButtonPointerDown}
                    onClick={(event) => {
                      event.stopPropagation();
                      selectIndex(index);
                    }}
                    title={`Slice ${slice}`}
                  >
                    {slice}
                    <span
                      className={`absolute -bottom-2 left-1/2 h-1.5 w-1.5 -translate-x-1/2 rounded-full transition ${
                        isActive ? "bg-slate-950" : "bg-slate-600"
                      }`}
                    />
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        <button
          className="inline-flex h-9 items-center gap-2 rounded-md border border-slate-700 bg-slate-900 px-3 text-xs font-semibold text-slate-200 transition hover:border-slate-500 hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-40"
          type="button"
          onClick={() => selectIndex(activeIndex + 1)}
          disabled={disabled || !canGoNext}
          title="Next slice"
        >
          <span className="hidden sm:inline">Next</span>
          <ChevronRight className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}
