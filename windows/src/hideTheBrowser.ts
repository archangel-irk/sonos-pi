/** Turn off what belongs to a browser and not to a program: its menu, and its keys to reload, print and search. */
export function hideTheBrowser() {
  addEventListener("contextmenu", (event) => event.preventDefault());

  addEventListener("keydown", (event) => {
    // The code is the place on the keyboard. The key would be another letter with a Russian layout.
    const isBrowserKey = ["F3", "F5", "F7"].includes(event.code)
      || (event.ctrlKey && /^Key[FGJOPRSU]$/.test(event.code));
    if (isBrowserKey) event.preventDefault();
  });
}
