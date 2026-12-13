// Garde-fous statiques sur le code de l'interface : ce qui permettrait d'injecter du
// HTML ou du code est interdit partout, même « juste pour un test ».
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

// fileURLToPath : un chemin valable aussi sous Windows (C:\...).
const SRC = fileURLToPath(new URL("../src/", import.meta.url));

function fichiersSource(dossier) {
  return readdirSync(dossier, { withFileTypes: true }).flatMap((e) => {
    const chemin = join(dossier, e.name);
    if (e.isDirectory()) return fichiersSource(chemin);
    return /\.(js|jsx)$/.test(e.name) ? [chemin] : [];
  });
}

const SOURCES = fichiersSource(SRC).map((chemin) => ({ chemin, code: readFileSync(chemin, "utf8") }));

test("les sources sont bien trouvées", () => {
  assert.ok(SOURCES.length >= 7, `seulement ${SOURCES.length} fichiers`);
});

const INTERDITS = [
  [/dangerouslySetInnerHTML/, "insère du HTML brut"],
  [/\.(inner|outer)HTML\b/, "insère du HTML brut"],
  [/insertAdjacentHTML/, "insère du HTML brut"],
  [/document\.write/, "insère du HTML brut"],
  [/\beval\s*\(/, "exécute une chaîne"],
  [/new Function\s*\(/, "exécute une chaîne"],
  [/set(Timeout|Interval)\s*\(\s*["'`]/, "exécute une chaîne"],
  [/localStorage|sessionStorage|document\.cookie/, "conserverait des questions sur le poste"],
  [/console\.(log|debug|info)\s*\(/, "afficherait des questions dans la console"],
];

for (const [motif, raison] of INTERDITS) {
  test(`aucun ${motif.source} (${raison})`, () => {
    const fautifs = SOURCES.filter((s) => motif.test(s.code)).map((s) => s.chemin);
    assert.deepEqual(fautifs, []);
  });
}

test('chaque target="_blank" est accompagné de rel="noopener noreferrer"', () => {
  for (const { chemin, code } of SOURCES) {
    const ouvertures = code.match(/target="_blank"/g)?.length ?? 0;
    const protections = code.match(/target="_blank" rel="noopener noreferrer"/g)?.length ?? 0;
    assert.equal(protections, ouvertures, chemin);
  }
});

test("aucun appel réseau ailleurs que dans lib/api.js", () => {
  const fautifs = SOURCES.filter((s) => /\bfetch\s*\(|XMLHttpRequest|WebSocket|sendBeacon/.test(s.code))
    .map((s) => s.chemin)
    .filter((chemin) => !chemin.endsWith(join("lib", "api.js")));
  assert.deepEqual(fautifs, []);
});
