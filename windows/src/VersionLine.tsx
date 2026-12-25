import { controller, type Update, type View } from "./controller";
import { Onward } from "./icons";
import "./VersionLine.css";

/** One quiet line about the program itself, and the way to the page of the updates. */
export function VersionLine({ view: { version, update, updated_from } }: { view: View }) {
  const isWaiting = update.state === "available";
  return (
    <button className="row is-one-line version-line" onClick={() => controller.openPage("updates")}>
      <span>Version {version}</span>
      <span className={isWaiting ? "version-state is-waiting" : "version-state"}>
        {updated_from !== null && !isWaiting ? `Updated from ${updated_from}` : describe(update)}
        <Onward />
      </span>
    </button>
  );
}

function describe(update: Update) {
  switch (update.state) {
    case "idle":
      return "Updates";
    case "checking":
      return "Checking";
    case "latest":
      return "Up to date";
    case "available":
      return `${update.version} is available`;
    case "downloading":
      return `Downloading ${update.version}, ${update.percent} %`;
    case "installing":
      return `Installing ${update.version}`;
    case "failed":
      return update.version === null ? "The last check failed" : `${update.version} was not installed`;
  }
}
