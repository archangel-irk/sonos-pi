import { controller, type Link, type View } from "./controller";
import { useAhead } from "./useAhead";
import { VersionLine } from "./VersionLine";
import "./Footer.css";

/** What the program itself is doing: its connection, its start, its version. */
export function Footer({ view }: { view: View }) {
  const [autostart, setAutostart] = useAhead(view.autostart);
  return (
    <footer>
      <LinkState link={view.link} />
      <label className="row">
        <span>Start with Windows</span>
        <input
          type="checkbox"
          role="switch"
          checked={autostart}
          onChange={(event) => {
            setAutostart(event.target.checked);
            controller.setAutostart(event.target.checked);
          }}
        />
      </label>
      <VersionLine view={view} />
    </footer>
  );
}

const LINK_TEXTS: Record<Link["state"], string> = {
  looking: "Looking for the controller",
  connected: "Connected to the controller",
  permission: "The controller asks for your permission",
  refused: "The controller refused this PC",
  lost: "No connection to the controller",
};

function LinkState({ link }: { link: Link }) {
  const canConnect = link.state === "lost" || link.state === "refused";
  return (
    <div className="row is-tall is-one-line">
      <div className={`link-state is-${link.state}`}>
        <div>{LINK_TEXTS[link.state]}</div>
        {link.state === "lost" && <div className="caption can-be-copied">{link.why}</div>}
        {link.state === "refused" && <div className="caption">Connect again, then turn the knob to the right</div>}
      </div>
      {canConnect && <button className="button is-main" onClick={controller.connectNow}>Connect now</button>}
    </div>
  );
}
