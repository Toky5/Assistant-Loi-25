import assert from "node:assert/strict";
import { describe, test } from "node:test";
import { formaterDuree, insecables } from "../src/lib/format.js";

const NBSP = " ";

describe("insecables", () => {
  test("les montants ne se coupent pas", () => {
    assert.equal(insecables("jusqu'à 25 000 000 $"), `jusqu'à 25${NBSP}000${NBSP}000${NBSP}$`);
  });

  test("les pourcentages ne se coupent pas", () => {
    assert.equal(insecables("4 % du chiffre"), `4${NBSP}% du chiffre`);
  });

  test("l'espace fine insécable est aussi normalisée", () => {
    assert.equal(insecables("10 000"), `10${NBSP}000`);
  });

  test("les autres espaces sont gardées", () => {
    assert.equal(insecables("article 12 et 3 jours"), "article 12 et 3 jours");
    assert.equal(insecables("1 2345"), "1 2345"); // pas un groupe de 3 chiffres
  });
});

describe("formaterDuree", () => {
  test("moins d'une seconde", () => {
    assert.equal(formaterDuree(0), "moins d’une seconde");
    assert.equal(formaterDuree(999), "moins d’une seconde");
  });

  test("secondes avec une décimale, virgule française", () => {
    assert.equal(formaterDuree(1000), `1${NBSP}s`);
    assert.equal(formaterDuree(4234), `4,2${NBSP}s`);
    assert.equal(formaterDuree(12960), `13${NBSP}s`);
  });
});
