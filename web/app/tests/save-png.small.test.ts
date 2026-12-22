// @vitest-environment happy-dom
import { afterEach, describe, expect, test, vi } from "vitest";
import { savePng } from "../src/save-png";

afterEach(() => {
  vi.restoreAllMocks();
});

const canvasGiving = (blob: Blob | null) => {
  const canvas = document.createElement("canvas");
  const toBlob = vi.fn((callback: BlobCallback) => {
    callback(blob);
  });
  canvas.toBlob = toBlob;
  return { canvas, toBlob };
};

const watchSaving = () => {
  const saved: { href: string; name: string }[] = [];
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
    this: HTMLAnchorElement,
  ) {
    saved.push({ href: this.href, name: this.download });
  });
  const create = vi
    .spyOn(URL, "createObjectURL")
    .mockReturnValue("blob:made-up");
  const revoke = vi.spyOn(URL, "revokeObjectURL");
  return { saved, create, revoke };
};

describe("savePng", () => {
  test("saves the PNG of the canvas under the name", () => {
    const blob = new Blob(["png"], { type: "image/png" });
    const { canvas, toBlob } = canvasGiving(blob);
    const { saved, create, revoke } = watchSaving();

    savePng(canvas, "wordcloud-all-all-100.png");

    expect(toBlob).toHaveBeenCalledWith(expect.any(Function), "image/png");
    expect(create).toHaveBeenCalledWith(blob);
    expect(saved).toStrictEqual([
      { href: "blob:made-up", name: "wordcloud-all-all-100.png" },
    ]);
    expect(revoke).toHaveBeenCalledWith("blob:made-up");
  });

  test("saves nothing when the canvas gives no PNG", () => {
    const { canvas } = canvasGiving(null);
    const { saved, create } = watchSaving();

    savePng(canvas, "wordcloud-all-all-100.png");

    expect(create).not.toHaveBeenCalled();
    expect(saved).toStrictEqual([]);
  });
});
