import assert from "node:assert/strict";
import { describe, test } from "node:test";
import { lienSur, numerosCites, paragraphes, segmenter } from "../src/lib/citations.js";

const URL_OK = "https://www.legisquebec.gouv.qc.ca/fr/document/lc/P-39.1#se:91";

describe("segmenter", () => {
  test("texte sans citation : un seul morceau", () => {
    assert.deepEqual(segmenter("Bonjour."), [{ type: "texte", valeur: "Bonjour." }]);
  });

  test("citation simple", () => {
    assert.deepEqual(segmenter("Voir [art. 3.5]."), [
      { type: "texte", valeur: "Voir " },
      { type: "citation", numeros: ["3.5"] },
      { type: "texte", valeur: "." },
    ]);
  });

  test("le numéro de partie « (2/3) » n'est pas un article", () => {
    assert.deepEqual(segmenter("[art. 3.5 (2/3)]"), [{ type: "citation", numeros: ["3.5"] }]);
  });

  test("plusieurs articles et variantes d'écriture", () => {
    assert.deepEqual(segmenter("[articles 3.5 et 3.7]")[0].numeros, ["3.5", "3.7"]);
    assert.deepEqual(segmenter("[arts 91, 92.1]")[0].numeros, ["91", "92.1"]);
    assert.deepEqual(segmenter("[ART. 12]")[0].numeros, ["12"]);
    assert.deepEqual(segmenter("[article 90.12]")[0].numeros, ["90.12"]);
  });

  test("deux citations dans la même ligne", () => {
    const types = segmenter("A [art. 1] B [art. 2] C").map((m) => m.type);
    assert.deepEqual(types, ["texte", "citation", "texte", "citation", "texte"]);
  });

  test("crochets sans numéro : laissés tels quels", () => {
    assert.deepEqual(segmenter("[art. ] et [note]"), [{ type: "texte", valeur: "[art. ] et [note]" }]);
  });

  test("gras Markdown", () => {
    assert.deepEqual(segmenter("Voir **ceci** [art. 3]"), [
      { type: "texte", valeur: "Voir " },
      { type: "gras", valeur: "ceci" },
      { type: "texte", valeur: " " },
      { type: "citation", numeros: ["3"] },
    ]);
  });

  test("le HTML reste du texte brut : aucune balise n'est interprétée ici", () => {
    const hostile = '<img src=x onerror="alert(1)">';
    assert.deepEqual(segmenter(hostile), [{ type: "texte", valeur: hostile }]);
  });

  test("ligne vide : aucun morceau", () => {
    assert.deepEqual(segmenter(""), []);
  });
});

describe("paragraphes", () => {
  test("coupe aux sauts de ligne, retire les espaces et les lignes vides", () => {
    const p = paragraphes("  Premier.  \n\n\n Second [art. 4].\n   \n");
    assert.equal(p.length, 2);
    assert.deepEqual(p[0], [{ type: "texte", valeur: "Premier." }]);
    assert.deepEqual(p[1][1], { type: "citation", numeros: ["4"] });
  });
});

describe("numerosCites", () => {
  test("ignore les parties et garde l'ordre", () => {
    assert.deepEqual(numerosCites(" 3.5 (2/3), 3.7 ( 1 / 2 )"), ["3.5", "3.7"]);
    assert.deepEqual(numerosCites("aucun"), []);
  });
});

describe("lienSur", () => {
  test("accepte LegisQuébec", () => {
    assert.equal(lienSur(URL_OK), URL_OK);
  });

  test("refuse tout le reste", () => {
    for (const url of [
      "javascript:alert(1)",
      "http://www.legisquebec.gouv.qc.ca/fr/document/lc/P-39.1",
      "https://www.legisquebec.gouv.qc.ca.pirate.com/",
      "https://pirate.com/?https://www.legisquebec.gouv.qc.ca/",
      " https://www.legisquebec.gouv.qc.ca/",
      "",
      undefined,
      null,
      42,
    ]) {
      assert.equal(lienSur(url), null, String(url));
    }
  });
});
