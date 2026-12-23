import { existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';

// Is the campus film in public/film? Checked when the site is built (or the dev server starts), so a copy
// without the film shows no dead link: "how it's built" then plays the live 3D intro.
const has = (name) => JSON.stringify(existsSync(fileURLToPath(new URL(`./public/film/${name}`, import.meta.url))));

// base './' so the build works from any sub-path (e.g. GitHub Pages)
export default defineConfig({
  base: './',
  define: { __CAMPUS_FILM__: has('ecu-campus-film.mp4'), __CAMPUS_POSTER__: has('ecu-campus-poster.jpg') },
  server: { host: '127.0.0.1', port: 5199, strictPort: true },
  preview: { host: '127.0.0.1', port: 5198, strictPort: true },
});
