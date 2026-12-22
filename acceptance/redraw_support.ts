/**
 * What the page writes on its visible canvas. A picture does not tell which words are on it,
 * so the calls of the browser's own canvas are watched, whoever makes them.
 */
import type { Page } from "@playwright/test";

export interface DrawnWord {
  text: string;
  /** Whether all of its ink lies within the image. */
  inside: boolean;
}

declare global {
  interface Window {
    acceptanceDrawnWords?: { text: string; inside: boolean }[];
  }
}

export class DrawnText {
  readonly #page: Page;

  private constructor(page: Page) {
    this.#page = page;
  }

  /** Call it before the page opens. */
  static async watch(page: Page): Promise<DrawnText> {
    await page.addInitScript(() => {
      const prototype = CanvasRenderingContext2D.prototype;
      const fillRect = Reflect.get(prototype, "fillRect");
      const fillText = Reflect.get(prototype, "fillText");
      prototype.fillRect = function (x, y, width, height) {
        const { canvas } = this;
        // The background covers what was there: a new image begins.
        if (
          canvas.isConnected &&
          width >= canvas.width &&
          height >= canvas.height
        ) {
          window.acceptanceDrawnWords = [];
        }
        fillRect.call(this, x, y, width, height);
      };
      prototype.fillText = function (text, x, y, maxWidth) {
        const { canvas } = this;
        // Text is also drawn on canvases that are never shown, to measure it.
        if (canvas.isConnected) {
          // The ink, and not the space that the text takes: that has blank edges.
          const ink = this.measureText(text);
          const transform = this.getTransform();
          const inside = [
            {
              x: x - ink.actualBoundingBoxLeft,
              y: y - ink.actualBoundingBoxAscent,
            },
            {
              x: x + ink.actualBoundingBoxRight,
              y: y + ink.actualBoundingBoxDescent,
            },
          ].every((corner) => {
            const point = transform.transformPoint(corner);
            // One pixel, because the measured edges are not whole pixels.
            return (
              point.x >= -1 &&
              point.x <= canvas.width + 1 &&
              point.y >= -1 &&
              point.y <= canvas.height + 1
            );
          });
          (window.acceptanceDrawnWords ??= []).push({ text, inside });
        }
        if (maxWidth === undefined) {
          fillText.call(this, text, x, y);
        } else {
          fillText.call(this, text, x, y, maxWidth);
        }
      };
    });
    return new DrawnText(page);
  }

  /** The words drawn since the visible canvas was last cleared. */
  async ofLastImage(): Promise<DrawnWord[]> {
    return this.#page.evaluate(() => window.acceptanceDrawnWords ?? []);
  }
}
