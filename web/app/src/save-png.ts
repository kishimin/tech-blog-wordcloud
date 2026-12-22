export type SavePng = (canvas: HTMLCanvasElement, name: string) => void;

export const savePng: SavePng = (canvas, name) => {
  canvas.toBlob((blob) => {
    if (blob === null) {
      return;
    }
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    link.click();
    // The click has already taken the file, so the URL can be let go at once.
    URL.revokeObjectURL(url);
  }, "image/png");
};
