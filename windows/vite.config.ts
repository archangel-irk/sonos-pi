import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  // Tauri opens this address while we develop, so the port may not be another one tomorrow.
  // The pretend controller reads the Python files of the real one, a folder up.
  server: { port: 5173, strictPort: true, fs: { allow: [".."] } },
  assetsInclude: ["**/*.npz"],  // the photographs of a saver, for the pretend controller
  build: {
    // The window runs in WebView2 only, which Windows keeps as new as Edge.
    target: "chrome140",
    // Making the style sheet shorter would write "animation-timeline: scroll()" in a way that
    // Chromium does not understand, and the twin would no longer shrink. It is read from the disk of
    // the PC, so a few more kilobytes cost nothing.
    cssMinify: false,
  },
});
