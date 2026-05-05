import { forwardRef, type CanvasHTMLAttributes } from "react";

export const SegmentationCanvasOverlay = forwardRef<HTMLCanvasElement, CanvasHTMLAttributes<HTMLCanvasElement>>(
  function SegmentationCanvasOverlay(props, ref) {
    return <canvas ref={ref} {...props} />;
  },
);
