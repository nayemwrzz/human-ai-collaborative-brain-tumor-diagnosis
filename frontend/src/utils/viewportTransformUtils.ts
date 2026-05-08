export interface ViewportTransform {
  scale: number;
  translateX: number;
  translateY: number;
}

export interface Point {
  x: number;
  y: number;
}

export const MAX_VIEWPORT_SCALE = 8;

export function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

export function fitScaleForViewport(imageWidth: number, imageHeight: number, viewportWidth: number, viewportHeight: number): number {
  if (imageWidth <= 0 || imageHeight <= 0 || viewportWidth <= 0 || viewportHeight <= 0) {
    return 1;
  }
  return Math.min(viewportWidth / imageWidth, viewportHeight / imageHeight) * 0.92;
}

export function centeredTransform(
  imageWidth: number,
  imageHeight: number,
  viewportWidth: number,
  viewportHeight: number,
  scale: number,
): ViewportTransform {
  return {
    scale,
    translateX: (viewportWidth - imageWidth * scale) / 2,
    translateY: (viewportHeight - imageHeight * scale) / 2,
  };
}

export function screenToImagePoint(screenX: number, screenY: number, transform: ViewportTransform): Point {
  return {
    x: (screenX - transform.translateX) / transform.scale,
    y: (screenY - transform.translateY) / transform.scale,
  };
}

export function imageToScreenPoint(imageX: number, imageY: number, transform: ViewportTransform): Point {
  return {
    x: imageX * transform.scale + transform.translateX,
    y: imageY * transform.scale + transform.translateY,
  };
}

export function clampTransform(
  transform: ViewportTransform,
  imageWidth: number,
  imageHeight: number,
  viewportWidth: number,
  viewportHeight: number,
): ViewportTransform {
  const scaledWidth = imageWidth * transform.scale;
  const scaledHeight = imageHeight * transform.scale;
  const minVisible = Math.min(80, viewportWidth * 0.35, viewportHeight * 0.35);

  let translateX = transform.translateX;
  let translateY = transform.translateY;

  if (scaledWidth <= viewportWidth) {
    translateX = (viewportWidth - scaledWidth) / 2;
  } else {
    translateX = clamp(translateX, viewportWidth - scaledWidth + minVisible, viewportWidth - minVisible);
  }

  if (scaledHeight <= viewportHeight) {
    translateY = (viewportHeight - scaledHeight) / 2;
  } else {
    translateY = clamp(translateY, viewportHeight - scaledHeight + minVisible, viewportHeight - minVisible);
  }

  return { ...transform, translateX, translateY };
}

export function zoomTransformAtPoint(
  transform: ViewportTransform,
  pointerX: number,
  pointerY: number,
  newScale: number,
  imageWidth: number,
  imageHeight: number,
  viewportWidth: number,
  viewportHeight: number,
): ViewportTransform {
  const imagePoint = screenToImagePoint(pointerX, pointerY, transform);
  const next = {
    scale: newScale,
    translateX: pointerX - imagePoint.x * newScale,
    translateY: pointerY - imagePoint.y * newScale,
  };
  return clampTransform(next, imageWidth, imageHeight, viewportWidth, viewportHeight);
}
