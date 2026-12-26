import { useFilms } from "./controller";
import "./SaverPreview.css";

const isCalm = matchMedia("(prefers-reduced-motion: reduce)");

/** The small round film of a saver. id null: no saver. */
export function SaverPreview({ id, title }: { id: string | null; title: string }) {
  const films = useFilms();

  if (id === null) return <div className="saver-preview is-none" />;
  // Not every saver needs a film. And at the first moment none is here yet.
  if (!films[id]) return <div className="saver-preview">{title.charAt(0)}</div>;
  const film = `data:image/webp;base64,${films[id]}`;
  if (isCalm.matches) {
    return <canvas className="saver-preview" width={144} height={144} ref={(canvas) => drawOnce(canvas, film)} />;
  }
  return <img className="saver-preview" src={film} alt="" />;
}

/** A film cannot be told to stand still. But drawn on a canvas only one picture of it remains. */
function drawOnce(canvas: HTMLCanvasElement | null, film: string) {
  const image = new Image();
  image.onload = () => canvas?.getContext("2d")?.drawImage(image, 0, 0, canvas.width, canvas.height);
  image.src = film;
}
