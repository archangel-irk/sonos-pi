// Covers for the invented tracks: quarter circles in a grid, another pattern for each seed.

const SIZE = 240;

const PALETTES = [
  ["#14213d", "#fca311", "#e5e5e5", "#e63946"],
  ["#0d3b4f", "#f4a261", "#e9c46a", "#2a9d8f"],
  ["#2b2d42", "#ef8354", "#bfc0c0", "#4f5d75"],
  ["#3d1f4e", "#f2c14e", "#f78154", "#5fad8c"],
];

const paper = document.createElement("canvas");
paper.width = paper.height = SIZE;
const canvas = paper.getContext("2d", { willReadFrequently: true })!;

export function coverOf(seed: number) {
  const random = chance(seed);
  const palette = PALETTES[seed % PALETTES.length]!;
  const pick = () => palette[Math.floor(random() * palette.length)]!;
  const tile = SIZE / 4;
  for (let x = 0; x < SIZE; x += tile) {
    for (let y = 0; y < SIZE; y += tile) {
      canvas.fillStyle = pick();
      canvas.fillRect(x, y, tile, tile);
      const corner = [x + (random() < 0.5 ? tile : 0), y + (random() < 0.5 ? tile : 0)] as const;
      canvas.save();
      canvas.beginPath();
      canvas.rect(x, y, tile, tile);
      canvas.clip();
      canvas.beginPath();
      canvas.arc(...corner, tile, 0, 7);
      canvas.fillStyle = pick();
      canvas.fill();
      canvas.restore();
    }
  }
  return canvas.getImageData(0, 0, SIZE, SIZE).data;
}

/** The address of a picture, as the window wants it. PNG: a JPEG would blur the colours. */
export function addressOf(pixels: ImageData) {
  canvas.putImageData(pixels, 0, 0);
  return paper.toDataURL("image/png");
}

/** Always the same "random" numbers for the same seed, each from 0 to 1. */
function chance(seed: number) {
  let state = seed * 7919 + 17;
  return () => {
    state = (state * 16807) % 2147483647;
    return state / 2147483647;
  };
}
