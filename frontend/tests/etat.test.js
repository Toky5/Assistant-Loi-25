import assert from "node:assert/strict";
import { describe, test } from "node:test";
import { rechercheEnCours, reduireEchanges } from "../src/lib/echanges.js";
import { LONGUEUR_MAX, LONGUEUR_MIN, toucheEnvoie, validerQuestion } from "../src/lib/question.js";

describe("reduireEchanges", () => {
  const vide = [];

  test("une nouvelle question s'ajoute en tête, en attente", () => {
    const un = reduireEchanges(vide, { type: "question", id: 1, question: "A ?" });
    const deux = reduireEchanges(un, { type: "question", id: 2, question: "B ?" });
    assert.deepEqual(deux, [
      { id: 2, question: "B ?", etat: "attente" },
      { id: 1, question: "A ?", etat: "attente" },
    ]);
    assert.deepEqual(vide, [], "l'état précédent n'est jamais modifié");
  });

  test("la réponse ne touche que son échange", () => {
    const avant = [
      { id: 2, question: "B ?", etat: "attente" },
      { id: 1, question: "A ?", etat: "ok", donnees: { reponse: "a" } },
    ];
    const apres = reduireEchanges(avant, { type: "reponse", id: 2, donnees: { reponse: "b" } });
    assert.deepEqual(apres[0], { id: 2, question: "B ?", etat: "ok", donnees: { reponse: "b" } });
    assert.equal(apres[1], avant[1], "l'autre échange est conservé tel quel");
  });

  test("une erreur ne touche que son échange", () => {
    const avant = [{ id: 1, question: "A ?", etat: "attente" }];
    const apres = reduireEchanges(avant, { type: "erreur", id: 1, message: "Panne." });
    assert.deepEqual(apres, [{ id: 1, question: "A ?", etat: "erreur", erreur: "Panne." }]);
    assert.deepEqual(reduireEchanges(avant, { type: "erreur", id: 9, message: "x" }), avant);
  });

  test("action inconnue : erreur explicite plutôt qu'un état faux", () => {
    assert.throws(() => reduireEchanges(vide, { type: "rien" }), /Action inconnue : rien/);
  });

  test("recherche en cours tant qu'un échange attend", () => {
    assert.equal(rechercheEnCours([]), false);
    assert.equal(rechercheEnCours([{ etat: "ok" }, { etat: "erreur" }]), false);
    assert.equal(rechercheEnCours([{ etat: "ok" }, { etat: "attente" }]), true);
  });
});

describe("validerQuestion", () => {
  test("mêmes bornes que l'API", () => {
    assert.equal(LONGUEUR_MIN, 3);
    assert.equal(LONGUEUR_MAX, 500);
  });

  test("trop courte, espaces compris : erreur", () => {
    for (const texte of ["", "  ", "ab", "  ab  ", "\n a \n"]) {
      assert.deepEqual(validerQuestion(texte), { erreur: "Écrivez au moins 3 caractères." }, JSON.stringify(texte));
    }
  });

  test("valide : renvoyée sans les espaces autour", () => {
    assert.deepEqual(validerQuestion("abc"), { question: "abc" });
    assert.deepEqual(validerQuestion("  Une question ?\n"), { question: "Une question ?" });
  });
});

describe("toucheEnvoie", () => {
  test("Entrée seule envoie", () => {
    assert.equal(toucheEnvoie({ key: "Enter", shiftKey: false, isComposing: false }), true);
  });

  test("Maj+Entrée, composition en cours ou autre touche : pas d'envoi", () => {
    assert.equal(toucheEnvoie({ key: "Enter", shiftKey: true, isComposing: false }), false);
    assert.equal(toucheEnvoie({ key: "Enter", shiftKey: false, isComposing: true }), false);
    assert.equal(toucheEnvoie({ key: "a", shiftKey: false, isComposing: false }), false);
  });
});
