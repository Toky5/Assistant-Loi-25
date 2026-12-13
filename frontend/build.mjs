// Construit l'interface dans app/static/dist/, que l'API sert telle quelle.
//   npm run build   -> version minifiée (production)
//   npm run watch   -> reconstruit à chaque modification (développement)
import { dirname } from "node:path";
import { fileURLToPath } from "node:url";
import * as esbuild from "esbuild";

const surveillance = process.argv.includes("--watch");

const options = {
  // Chemins relatifs à ce fichier : « node frontend/build.mjs » marche depuis n'importe quel dossier.
  absWorkingDir: dirname(fileURLToPath(import.meta.url)),
  // Sous Windows, « app.jsx » et « App.jsx » seraient le même fichier : le point d'entrée s'appelle main.jsx.
  entryPoints: { app: "src/main.jsx" },
  bundle: true,
  outdir: "../app/static/dist",
  jsx: "automatic",
  target: ["es2020"],
  minify: !surveillance,
  sourcemap: surveillance,
  legalComments: "none",
  define: { "process.env.NODE_ENV": JSON.stringify(surveillance ? "development" : "production") },
  logLevel: "info",
};

if (surveillance) {
  const contexte = await esbuild.context(options);
  await contexte.watch();
  console.log("Surveillance de src/ : chaque modification reconstruit l'interface.");
} else {
  await esbuild.build(options);
}
