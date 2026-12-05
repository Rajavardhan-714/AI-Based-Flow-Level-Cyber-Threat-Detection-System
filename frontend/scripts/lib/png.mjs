/**
 * png.mjs — a tiny, dependency-free PNG codec.
 *
 * Only what the visual audit needs: 8-bit, non-interlaced PNGs with colour type
 * 0 (gray), 2 (RGB), 4 (gray+alpha) or 6 (RGBA). Palette images (type 3) are
 * rejected loudly rather than mis-decoded.
 *
 * Node's built-in zlib does the compression; CRC32 is implemented here.
 */

import zlib from 'node:zlib';

const SIGNATURE = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);

const CRC_TABLE = (() => {
  const table = new Uint32Array(256);
  for (let n = 0; n < 256; n += 1) {
    let c = n;
    for (let k = 0; k < 8; k += 1) {
      c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    }
    table[n] = c >>> 0;
  }
  return table;
})();

function crc32(buffer) {
  let c = 0xffffffff;
  for (let i = 0; i < buffer.length; i += 1) {
    c = CRC_TABLE[(c ^ buffer[i]) & 0xff] ^ (c >>> 8);
  }
  return (c ^ 0xffffffff) >>> 0;
}

const CHANNELS = { 0: 1, 2: 3, 4: 2, 6: 4 };

function paeth(a, b, c) {
  const p = a + b - c;
  const pa = Math.abs(p - a);
  const pb = Math.abs(p - b);
  const pc = Math.abs(p - c);
  if (pa <= pb && pa <= pc) return a;
  if (pb <= pc) return b;
  return c;
}

/** Decode a PNG buffer into { width, height, data } where data is RGBA. */
export function decodePNG(buffer) {
  if (!buffer.subarray(0, 8).equals(SIGNATURE)) {
    throw new Error('Not a PNG file');
  }

  let offset = 8;
  let width = 0;
  let height = 0;
  let bitDepth = 0;
  let colorType = 0;
  let interlace = 0;
  const idat = [];

  while (offset < buffer.length) {
    const length = buffer.readUInt32BE(offset);
    const type = buffer.toString('ascii', offset + 4, offset + 8);
    const dataStart = offset + 8;
    const dataEnd = dataStart + length;

    if (type === 'IHDR') {
      width = buffer.readUInt32BE(dataStart);
      height = buffer.readUInt32BE(dataStart + 4);
      bitDepth = buffer[dataStart + 8];
      colorType = buffer[dataStart + 9];
      // compression (10) and filter (11) must be 0
      interlace = buffer[dataStart + 12];
    } else if (type === 'IDAT') {
      idat.push(buffer.subarray(dataStart, dataEnd));
    } else if (type === 'IEND') {
      break;
    }

    offset = dataEnd + 4; // skip CRC
  }

  if (bitDepth !== 8) throw new Error(`Unsupported bit depth: ${bitDepth}`);
  if (interlace !== 0) throw new Error('Interlaced PNGs are not supported');
  const channels = CHANNELS[colorType];
  if (!channels) throw new Error(`Unsupported colour type: ${colorType}`);

  const inflated = zlib.inflateSync(Buffer.concat(idat));
  const stride = width * channels;
  const expected = height * (stride + 1);
  if (inflated.length < expected) {
    throw new Error(`Truncated image data: ${inflated.length} < ${expected}`);
  }

  const data = new Uint8Array(width * height * 4);
  let prev = new Uint8Array(stride);

  for (let y = 0; y < height; y += 1) {
    const rowStart = y * (stride + 1);
    const filter = inflated[rowStart];
    const row = inflated.subarray(rowStart + 1, rowStart + 1 + stride);
    const reconstructed = new Uint8Array(stride);

    for (let x = 0; x < stride; x += 1) {
      const left = x >= channels ? reconstructed[x - channels] : 0;
      const up = prev[x];
      const upLeft = x >= channels ? prev[x - channels] : 0;
      const raw = row[x];
      let value;
      switch (filter) {
        case 0: value = raw; break;
        case 1: value = raw + left; break;
        case 2: value = raw + up; break;
        case 3: value = raw + ((left + up) >> 1); break;
        case 4: value = raw + paeth(left, up, upLeft); break;
        default: throw new Error(`Unknown PNG filter: ${filter}`);
      }
      reconstructed[x] = value & 0xff;
    }

    const out = y * width * 4;
    for (let x = 0; x < width; x += 1) {
      const s = x * channels;
      const d = out + x * 4;
      if (channels === 1) {
        data[d] = reconstructed[s];
        data[d + 1] = reconstructed[s];
        data[d + 2] = reconstructed[s];
        data[d + 3] = 255;
      } else if (channels === 2) {
        data[d] = reconstructed[s];
        data[d + 1] = reconstructed[s];
        data[d + 2] = reconstructed[s];
        data[d + 3] = reconstructed[s + 1];
      } else if (channels === 3) {
        data[d] = reconstructed[s];
        data[d + 1] = reconstructed[s + 1];
        data[d + 2] = reconstructed[s + 2];
        data[d + 3] = 255;
      } else {
        data[d] = reconstructed[s];
        data[d + 1] = reconstructed[s + 1];
        data[d + 2] = reconstructed[s + 2];
        data[d + 3] = reconstructed[s + 3];
      }
    }

    prev = reconstructed;
  }

  return { width, height, data };
}

function chunk(type, data) {
  const typeBuf = Buffer.from(type, 'ascii');
  const length = Buffer.alloc(4);
  length.writeUInt32BE(data.length, 0);
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(Buffer.concat([typeBuf, data])), 0);
  return Buffer.concat([length, typeBuf, data, crc]);
}

/** Encode RGBA pixels as an 8-bit RGB(A) PNG. */
export function encodePNG(width, height, rgba, { alpha = false } = {}) {
  const channels = alpha ? 4 : 3;
  const stride = width * channels;
  const raw = Buffer.alloc(height * (stride + 1));

  for (let y = 0; y < height; y += 1) {
    const rowStart = y * (stride + 1);
    raw[rowStart] = 0; // filter: none
    for (let x = 0; x < width; x += 1) {
      const s = (y * width + x) * 4;
      const d = rowStart + 1 + x * channels;
      raw[d] = rgba[s];
      raw[d + 1] = rgba[s + 1];
      raw[d + 2] = rgba[s + 2];
      if (alpha) raw[d + 3] = rgba[s + 3];
    }
  }

  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(width, 0);
  ihdr.writeUInt32BE(height, 4);
  ihdr[8] = 8; // bit depth
  ihdr[9] = alpha ? 6 : 2; // colour type
  ihdr[10] = 0; // compression
  ihdr[11] = 0; // filter
  ihdr[12] = 0; // interlace

  return Buffer.concat([
    SIGNATURE,
    chunk('IHDR', ihdr),
    chunk('IDAT', zlib.deflateSync(raw, { level: 9 })),
    chunk('IEND', Buffer.alloc(0)),
  ]);
}

/** Area-average resize to an exact width/height. */
export function resizeBox(image, targetWidth, targetHeight) {
  const { width, height, data } = image;
  const out = new Uint8Array(targetWidth * targetHeight * 4);
  const scaleX = width / targetWidth;
  const scaleY = height / targetHeight;

  for (let ty = 0; ty < targetHeight; ty += 1) {
    const y0 = Math.floor(ty * scaleY);
    const y1 = Math.max(y0 + 1, Math.floor((ty + 1) * scaleY));
    for (let tx = 0; tx < targetWidth; tx += 1) {
      const x0 = Math.floor(tx * scaleX);
      const x1 = Math.max(x0 + 1, Math.floor((tx + 1) * scaleX));
      let r = 0, g = 0, b = 0, a = 0, n = 0;
      for (let y = y0; y < y1 && y < height; y += 1) {
        for (let x = x0; x < x1 && x < width; x += 1) {
          const i = (y * width + x) * 4;
          r += data[i];
          g += data[i + 1];
          b += data[i + 2];
          a += data[i + 3];
          n += 1;
        }
      }
      const o = (ty * targetWidth + tx) * 4;
      out[o] = Math.round(r / n);
      out[o + 1] = Math.round(g / n);
      out[o + 2] = Math.round(b / n);
      out[o + 3] = Math.round(a / n);
    }
  }

  return { width: targetWidth, height: targetHeight, data: out };
}

/** Crop to a bounding box, clamped to the image. */
export function crop(image, box) {
  const x0 = Math.max(0, Math.min(image.width - 1, Math.floor(box.x)));
  const y0 = Math.max(0, Math.min(image.height - 1, Math.floor(box.y)));
  const x1 = Math.max(x0 + 1, Math.min(image.width, Math.ceil(box.x + box.width)));
  const y1 = Math.max(y0 + 1, Math.min(image.height, Math.ceil(box.y + box.height)));
  const width = x1 - x0;
  const height = y1 - y0;
  const out = new Uint8Array(width * height * 4);
  for (let y = 0; y < height; y += 1) {
    const s = ((y + y0) * image.width + (x0)) * 4;
    out.set(image.data.subarray(s, s + width * 4), y * width * 4);
  }
  return { width, height, data: out };
}

/**
 * Find the bounding box of non-background content. Stitch mobile exports are a
 * phone mock centred on a flat canvas; this isolates the phone.
 */
export function contentBoundingBox(image, threshold = 24) {
  const { width, height, data } = image;
  const bgIndex = (Math.floor(height / 2) * width + 2) * 4;
  const bg = [data[bgIndex], data[bgIndex + 1], data[bgIndex + 2]];

  let minX = width, minY = height, maxX = -1, maxY = -1;
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const i = (y * width + x) * 4;
      const delta = Math.max(
        Math.abs(data[i] - bg[0]),
        Math.abs(data[i + 1] - bg[1]),
        Math.abs(data[i + 2] - bg[2])
      );
      if (delta > threshold) {
        if (x < minX) minX = x;
        if (x > maxX) maxX = x;
        if (y < minY) minY = y;
        if (y > maxY) maxY = y;
      }
    }
  }

  if (maxX < 0) return { x: 0, y: 0, width, height };
  const area = (maxX - minX + 1) * (maxY - minY + 1);
  // If the "content" fills almost everything, there is no frame to strip.
  if (area > width * height * 0.985) return { x: 0, y: 0, width, height };
  return { x: minX, y: minY, width: maxX - minX + 1, height: maxY - minY + 1 };
}

/** Dominant colours after 4-bit-per-channel quantisation. */
export function dominantColors(image, count = 6) {
  const bins = new Map();
  const { data } = image;
  const total = image.width * image.height;
  for (let i = 0; i < data.length; i += 4) {
    const key =
      ((data[i] >> 4) << 8) | ((data[i + 1] >> 4) << 4) | (data[i + 2] >> 4);
    bins.set(key, (bins.get(key) || 0) + 1);
  }
  return [...bins.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, count)
    .map(([key, n]) => {
      const r = ((key >> 8) & 0xf) * 17;
      const g = ((key >> 4) & 0xf) * 17;
      const b = (key & 0xf) * 17;
      const hex = '#' + [r, g, b].map((v) => v.toString(16).padStart(2, '0')).join('');
      return { hex, share: Number((n / total).toFixed(4)) };
    });
}

export { SIGNATURE };
