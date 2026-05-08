import { AnimatedSliceSlider } from "./AnimatedSliceSlider";

interface SliceNavigatorProps {
  currentSlice: number;
  sliceIndices: number[];
  onSliceChange: (slice: number) => void;
}

export function SliceNavigator({ currentSlice, sliceIndices, onSliceChange }: SliceNavigatorProps) {
  return (
    <AnimatedSliceSlider
      selectedSlices={sliceIndices}
      activeSlice={currentSlice}
      onChangeSlice={onSliceChange}
    />
  );
}
