import { type CSSProperties, useEffect, useRef } from "react";
import { controller, type View } from "./controller";
import { Back } from "./icons";
import { knobColor } from "./knobColor";
import { linesOf, type Release, RELEASES } from "./releases";
import { UpdateState } from "./UpdateState";
import "./Updates.css";

// On this page the colour does not follow the volume: nobody sees the ring here, and the red of a
// muted Spotify would look like an error. It is the colour at the end of the ruler, where the way leads.
const color = { "--knob": knobColor(100) } as CSSProperties;

/**
 * The page of the updates. It lies over the main page, which waits behind it as it was left.
 *
 * A <dialog> already does what such a page needs: Escape closes it, the Tab key does not leave it, and
 * at the end the focus is where it was before.
 */
export function Updates({ view }: { view: View }) {
  const { version, update, updated_from } = view;
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    dialog.current!.showModal();
    dialog.current!.focus(); // the page itself, or the first button would have a frame around it
  }, []);

  // Right after an update everything newer than the old version is news, otherwise what is waiting.
  const readUntil = updated_from === null ? 0 : RELEASES.findIndex((release) => release.version === updated_from);
  const waiting = "notes" in update ? [{ version: update.version, news: linesOf(update.notes) }] : [];
  const news = waiting.length > 0 ? waiting : RELEASES.slice(0, Math.max(readUntil, 0));
  const before = waiting.length > 0 ? RELEASES : RELEASES.slice(news.length);

  return (
    <dialog
      ref={dialog}
      className="updates"
      style={color}
      aria-label="Updates"
      tabIndex={-1}
      onClose={() => controller.openPage("main")}
    >
      <header>
        <button className="back" aria-label="Back" title="Back" onClick={() => dialog.current!.close()}><Back /></button>
        <h1>Updates</h1>
        {"checked_at" in update && <span className="caption">checked at {update.checked_at}</span>}
      </header>
      <UpdateState view={view} />
      <div className="releases">
        {news.map((release) => (
          <News key={release.version} release={release} title={`What is new in ${release.version}`} />
        ))}
        <div className="releases-before">
          {before.map((release) => (
            <News
              key={release.version}
              release={release}
              title={release.version}
              hint={release.version === version ? "this version" : undefined}
            />
          ))}
        </div>
      </div>
    </dialog>
  );
}

function News({ release, title, hint }: { release: Release; title: string; hint?: string }) {
  if (release.news.length === 0) return null; // a version without notes, or an update that is tried again
  return (
    <section>
      <div className="heading">
        <h2>{title}</h2>
        {hint && <span className="caption">{hint}</span>}
      </div>
      <ul>
        {release.news.map((line, index) => <li key={index}>{line}</li>)}
      </ul>
    </section>
  );
}
