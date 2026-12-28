// Reads page images in the browser. Nothing leaves the user's network.
export async function recognise(staticUrl, images, onProgress) {
  const { default: Tesseract } = await import("./ocr/tesseract.esm.min.js");
  const base = new URL(`${staticUrl}/ocr`, location.href).href;
  let page = 0;
  let failure;
  const worker = await Tesseract.createWorker(["pol", "eng"], 1, {
    workerPath: `${base}/worker.min.js`,
    corePath: base,
    langPath: base,
    workerBlobURL: false,
    logger: ({ status, progress }) => {
      if (status === "recognizing text") onProgress((page + progress) / images.length);
    },
    errorHandler: (error) => { failure = error; },
  });
  try {
    // Local thresholds, because a photo is rarely lit evenly.
    await worker.setParameters({ thresholding_method: "2" });
    const pages = [];
    for (; page < images.length; page++) {
      const { data } = await worker.recognize(images[page], { rotateAuto: true }, { text: false, blocks: true });
      if (failure) throw new Error(failure);
      const { width, height } = await createImageBitmap(images[page]);
      pages.push(toWords(data.blocks ?? [], data.rotateRadians ?? 0, width, height));
    }
    return pages;
  } finally {
    await worker.terminate();
  }
}

/**
 * Flatten the OCR result to [text, x0, y0, x1, y1, left, top, right, bottom].
 * The first box is on the page made level, for reading. The second one is on
 * the image as it is, in fractions of its size, for hiding the word.
 */
export function toWords(blocks, turned, imageWidth, imageHeight) {
  const lines = blocks.flatMap((b) => b.paragraphs.flatMap((p) => p.lines));
  const slopes = lines
    .filter((l) => l.words.length > 1 && l.baseline.x1 - l.baseline.x0 > 100 && l.confidence > 60)
    .map((l) => Math.atan2(l.baseline.y1 - l.baseline.y0, l.baseline.x1 - l.baseline.x0))
    .sort((a, b) => a - b);
  const angle = slopes[Math.floor(slopes.length / 2)] ?? 0;
  const [cos, sin] = [Math.cos(angle), Math.sin(angle)];
  // Tesseract turned the image around its centre before reading it.
  const [turnCos, turnSin] = [Math.cos(turned), Math.sin(turned)];
  const onImage = (x, y, width, height) => {
    const [dx, dy] = [x - imageWidth / 2, y - imageHeight / 2];
    const px = 0.5 + (dx * turnCos + dy * turnSin) / imageWidth;
    const py = 0.5 + (dy * turnCos - dx * turnSin) / imageHeight;
    const w = width / 2 / imageWidth;
    const h = (height + width * Math.abs(turnSin)) / 2 / imageHeight;
    return [px - w, py - h, px + w, py + h];
  };
  const words = [];
  for (const { words: found, rowAttributes } of lines) {
    const half = rowAttributes.rowHeight / 2;
    for (const { text, bbox, confidence } of found) {
      if (confidence <= 20 || !text.trim()) continue;
      const x = (bbox.x0 + bbox.x1) / 2;
      const y = (bbox.y0 + bbox.y1) / 2;
      const width = (bbox.x1 - bbox.x0) / 2;
      const [cx, cy] = [x * cos + y * sin, y * cos - x * sin];
      words.push([text.slice(0, 200), cx - width, cy - half, cx + width, cy + half,
        ...onImage(x, y, bbox.x1 - bbox.x0, bbox.y1 - bbox.y0)]);
    }
  }
  return words.slice(0, 5000);
}
