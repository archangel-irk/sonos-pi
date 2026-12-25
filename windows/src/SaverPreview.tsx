import "./SaverPreview.css";

// All files of the folder as { "./previews/matrix.webp": address }. Vite writes this list when it builds.
const FILES = import.meta.glob<string>("./previews/*.webp", { eager: true, query: "?url", import: "default" });

const isCalm = matchMedia("(prefers-reduced-motion: reduce)");

/** The small round film of a saver. id null: no saver. */
export function SaverPreview({ id, title }: { id: string | null; title: string }) {
  const film = FILES[`./previews/${id}.webp`];

  if (id === null) return <div className="saver-preview is-none" />;
  // The controller is newer than this program and knows a saver that we have no film of.
  if (!film) return <div className="saver-preview">{title.charAt(0)}</div>;
  if (isCalm.matches) {
    return <canvas className="saver-preview" width={120} height={120} ref={(canvas) => drawOnce(canvas, film)} />;
  }
  return <img className="saver-preview" src={film} alt="" />;
}

/** A film cannot be told to stand still. But drawn on a canvas only one picture of it remains. */
function drawOnce(canvas: HTMLCanvasElement | null, film: string) {
  const image = new Image();
  image.onload = () => canvas?.getContext("2d")?.drawImage(image, 0, 0, canvas.width, canvas.height);
  image.src = film;
}
