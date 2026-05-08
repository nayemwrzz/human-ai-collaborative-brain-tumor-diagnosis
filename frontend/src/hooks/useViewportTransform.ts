import { useCallback, useEffect, useMemo, useState } from "react";

import {
  MAX_VIEWPORT_SCALE,
  centeredTransform,
  clamp,
  clampTransform,
  fitScaleForViewport,
  imageToScreenPoint as imageToScreenPointUtil,
  screenToImagePoint as screenToImagePointUtil,
  zoomTransformAtPoint,
  type Point,
  type ViewportTransform,
} from "../utils/viewportTransformUtils";

interface UseViewportTransformOptions {
  imageWidth: number;
  imageHeight: number;
}

interface ViewportSize {
  width: number;
  height: number;
}

export function useViewportTransform({ imageWidth, imageHeight }: UseViewportTransformOptions) {
  const [viewportElement, setViewportElement] = useState<HTMLDivElement | null>(null);
  const [viewportSize, setViewportSize] = useState<ViewportSize>({ width: 0, height: 0 });
  const [transform, setTransform] = useState<ViewportTransform>({ scale: 1, translateX: 0, translateY: 0 });
  const viewportRef = useCallback((element: HTMLDivElement | null) => {
    setViewportElement(element);
  }, []);

  const fitScale = useMemo(
    () => fitScaleForViewport(imageWidth, imageHeight, viewportSize.width, viewportSize.height),
    [imageWidth, imageHeight, viewportSize.height, viewportSize.width],
  );
  const minScale = Math.min(1, fitScale || 1);

  useEffect(() => {
    const element = viewportElement;
    if (!element) {
      return;
    }

    const updateSize = () => {
      const rect = element.getBoundingClientRect();
      setViewportSize({ width: rect.width, height: rect.height });
    };
    updateSize();

    const resizeObserver = new ResizeObserver(updateSize);
    resizeObserver.observe(element);
    return () => resizeObserver.disconnect();
  }, [viewportElement]);

  useEffect(() => {
    if (!imageWidth || !imageHeight || !viewportSize.width || !viewportSize.height) {
      return;
    }
    const scale = fitScale || 1;
    setTransform(centeredTransform(imageWidth, imageHeight, viewportSize.width, viewportSize.height, scale));
  }, [fitScale, imageHeight, imageWidth, viewportSize.height, viewportSize.width]);

  const fitToScreen = useCallback(() => {
    if (!viewportSize.width || !viewportSize.height) {
      return;
    }
    const scale = fitScale || 1;
    setTransform(centeredTransform(imageWidth, imageHeight, viewportSize.width, viewportSize.height, scale));
  }, [fitScale, imageHeight, imageWidth, viewportSize.height, viewportSize.width]);

  const setOneToOne = useCallback(() => {
    if (!viewportSize.width || !viewportSize.height) {
      return;
    }
    setTransform(centeredTransform(imageWidth, imageHeight, viewportSize.width, viewportSize.height, 1));
  }, [imageHeight, imageWidth, viewportSize.height, viewportSize.width]);

  const resetView = fitToScreen;

  const zoomAtPoint = useCallback(
    (clientX: number, clientY: number, nextScale: number) => {
      if (!viewportElement || !viewportSize.width || !viewportSize.height) {
        return;
      }
      const rect = viewportElement.getBoundingClientRect();
      const pointerX = clientX - rect.left;
      const pointerY = clientY - rect.top;
      const clampedScale = clamp(nextScale, minScale, MAX_VIEWPORT_SCALE);
      setTransform((current) =>
        zoomTransformAtPoint(current, pointerX, pointerY, clampedScale, imageWidth, imageHeight, viewportSize.width, viewportSize.height),
      );
    },
    [imageHeight, imageWidth, minScale, viewportElement, viewportSize.height, viewportSize.width],
  );

  const zoomByAtPoint = useCallback(
    (clientX: number, clientY: number, factor: number) => {
      if (!viewportElement || !viewportSize.width || !viewportSize.height) {
        return;
      }
      const rect = viewportElement.getBoundingClientRect();
      const pointerX = clientX - rect.left;
      const pointerY = clientY - rect.top;
      setTransform((current) => {
        const nextScale = clamp(current.scale * factor, minScale, MAX_VIEWPORT_SCALE);
        return zoomTransformAtPoint(current, pointerX, pointerY, nextScale, imageWidth, imageHeight, viewportSize.width, viewportSize.height);
      });
    },
    [imageHeight, imageWidth, minScale, viewportElement, viewportSize.height, viewportSize.width],
  );

  const zoomByCenter = useCallback(
    (factor: number) => {
      if (!viewportElement) {
        return;
      }
      const rect = viewportElement.getBoundingClientRect();
      zoomByAtPoint(rect.left + rect.width / 2, rect.top + rect.height / 2, factor);
    },
    [viewportElement, zoomByAtPoint],
  );

  const panBy = useCallback(
    (dx: number, dy: number) => {
      setTransform((current) =>
        clampTransform(
          { ...current, translateX: current.translateX + dx, translateY: current.translateY + dy },
          imageWidth,
          imageHeight,
          viewportSize.width,
          viewportSize.height,
        ),
      );
    },
    [imageHeight, imageWidth, viewportSize.height, viewportSize.width],
  );

  const screenToImagePoint = useCallback(
    (clientX: number, clientY: number): Point | null => {
      if (!viewportElement) {
        return null;
      }
      const rect = viewportElement.getBoundingClientRect();
      return screenToImagePointUtil(clientX - rect.left, clientY - rect.top, transform);
    },
    [transform, viewportElement],
  );

  const imageToScreenPoint = useCallback(
    (imageX: number, imageY: number): Point => imageToScreenPointUtil(imageX, imageY, transform),
    [transform],
  );

  return {
    viewportRef,
    viewportSize,
    transform,
    fitScale,
    minScale,
    maxScale: MAX_VIEWPORT_SCALE,
    fitToScreen,
    setOneToOne,
    resetView,
    zoomAtPoint,
    zoomByAtPoint,
    zoomByCenter,
    panBy,
    screenToImagePoint,
    imageToScreenPoint,
  };
}
