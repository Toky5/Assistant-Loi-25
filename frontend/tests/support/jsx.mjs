// Permet à node:test d'importer les composants .jsx : esbuild les traduit en
// JavaScript au chargement, comme le fait le build. Les imports de CSS sont ignorés.
import { readFileSync } from "node:fs";
import { registerHooks } from "node:module";
import { fileURLToPath } from "node:url";
import { transformSync } from "esbuild";

registerHooks({
  load(url, context, nextLoad) {
    if (url.endsWith(".jsx")) {
      const chemin = fileURLToPath(url);
      const { code } = transformSync(readFileSync(chemin, "utf8"), {
        loader: "jsx",
        jsx: "automatic",
        format: "esm",
        sourcefile: chemin,
        sourcemap: "inline",
      });
      return { format: "module", source: code, shortCircuit: true };
    }
    if (url.endsWith(".css")) return { format: "module", source: "", shortCircuit: true };
    return nextLoad(url, context);
  },
});
