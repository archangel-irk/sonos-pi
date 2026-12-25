import changelog from "../CHANGELOG.md?raw";

export interface Release {
  version: string;
  news: string[];
}

/** What was new in each version, the newest one first. The file is compiled in, so it ends with ours. */
export const RELEASES: Release[] = changelog
  .split(/^## /m)
  .slice(1) // before the first version is a word to whoever writes the file
  .map((part) => {
    const [version = "", ...rest] = part.split("\n");
    return { version: version.trim(), news: linesOf(rest.join("\n")) };
  });

/** "- one\n- two" without the dashes. */
export function linesOf(notes: string) {
  return notes.split("\n").map((line) => line.replace(/^\s*-\s/, "").trim()).filter(Boolean);
}
