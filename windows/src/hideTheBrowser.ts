/** Turn off what belongs to a browser and not to a program: its menu, and its keys to reload, print and search. */
export function hideTheBrowser() {
  addEventListener("contextmenu", (event) => event.preventDefault());

  addEventListener("keydown", (event) => {
    const isBrowserKey = ["F3", "F5", "F7"].includes(event.key)
      || (event.ctrlKey && ["f", "g", "j", "o", "p", "r", "s", "u"].includes(event.key.toLowerCase()));
    if (isBrowserKey) event.preventDefault();
  });
}
