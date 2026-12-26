import { controller, type View } from "./controller";
import { Shield } from "./icons";
import { type Reading, Ruler } from "./Ruler";

interface Look {
  /** The numbers at the two ends of the ruler. */
  ends: End[];
  reading: Reading;
  title: string;
  text: string;
  /** What the computer said, for whoever wants to repair it. */
  details?: string;
  /** While something runs it stays, so that nothing below it jumps, but a click does nothing. */
  button: { text: string; isMain?: boolean; onClick?: () => void };
}

interface End {
  caption: string;
  version: string;
}

/** Where the program is on its way to the next version, and the one button that leads on. */
export function UpdateState({ view }: { view: View }) {
  const { ends, reading, title, text, details, button } = lookOf(view);
  return (
    <section className="update-state">
      <div className="update-ends">
        {ends.map(({ caption, version }) => (
          <div key={caption}>
            <div className="caption">{caption}</div>
            <div className="update-version">{version}</div>
          </div>
        ))}
      </div>
      <Ruler reading={reading} />
      <div role="status">
        <h2>{title}</h2>
        <p>{text}</p>
        {details && <p className="caption can-be-copied">{details}</p>}
      </div>
      {/* Not "disabled" while something runs: the browser would take the focus away from it. */}
      <button
        className={button.isMain ? "button is-main" : "button"}
        aria-disabled={!button.onClick}
        onClick={button.onClick}
      >
        {button.text}
      </button>
      <p className="caption update-promise">
        <Shield />
        Only versions signed on your home server can be installed, and only with your click.
      </p>
    </section>
  );
}

function lookOf({ version, update, updated_from }: View): Look {
  const check = (text: string) => ({ text, onClick: controller.checkForUpdates });
  const install = (newer: string, text: string) => (
    { text, isMain: true, onClick: () => controller.installUpdate(newer) }
  );
  const alone = [{ caption: "This version", version }];
  const towards = (newer: string) => [...alone, { caption: "New version", version: newer }];

  // It is there until the next click on a button. Meanwhile the program may have looked by itself, but
  // only a version that waits is more important.
  if (updated_from !== null && update.state !== "available") {
    return {
      ends: [{ caption: "Before", version: updated_from }, ...alone],
      reading: 100,
      title: `Updated to ${version}`,
      text: "See below what is new in it.",
      button: check("Check for updates"),
    };
  }

  switch (update.state) {
    case "idle":
    case "latest":
      return {
        ends: alone,
        reading: update.state === "latest" ? 100 : "off",
        title: update.state === "latest" ? "This is the latest version" : "Not checked yet",
        text: "Sonos Controller checks by itself every six hours.",
        button: check("Check for updates"),
      };
    case "checking":
      return {
        ends: alone,
        reading: "searching",
        title: "Checking for updates",
        text: "This takes only a moment.",
        button: { text: "Check for updates" },
      };
    case "available":
      return {
        ends: towards(update.version),
        reading: 0,
        title: `Version ${update.version} is available`,
        text: "Updating closes this window for a moment.",
        button: install(update.version, `Update to ${update.version}`),
      };
    case "downloading":
      return {
        ends: towards(update.version),
        reading: update.percent,
        title: `Downloading ${update.version}`,
        text: "The download goes on if you close the window.",
        button: { text: `Update to ${update.version}` },
      };
    case "installing":
      return {
        ends: towards(update.version),
        reading: "finishing",
        title: `Installing ${update.version}`,
        text: "The window closes and comes back by itself.",
        button: { text: `Update to ${update.version}` },
      };
    case "failed": {
      const newer = update.version;
      const [text = "", details] = update.why.split("\n");
      return {
        ends: newer === null ? alone : towards(newer),
        reading: "off",
        title: newer === null ? "Could not check for updates" : `${newer} was not installed`,
        text,
        details,
        button: newer === null ? { ...check("Try again"), isMain: true } : install(newer, "Try again"),
      };
    }
  }
}
