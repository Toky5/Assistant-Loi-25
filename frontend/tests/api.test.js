import assert from "node:assert/strict";
import { describe, test } from "node:test";
import { MESSAGE_INATTENDU, MESSAGE_INJOIGNABLE, MESSAGE_INVALIDE, poserQuestion } from "../src/lib/api.js";

/** Faux fetch : enregistre l'appel et renvoie la réponse demandée. */
function fauxFetch({ status = 200, corps = {}, json = true } = {}) {
  const appels = [];
  const fetchImpl = async (url, options) => {
    appels.push({ url, options });
    return {
      ok: status >= 200 && status < 300,
      status,
      json: async () => {
        if (!json) throw new SyntaxError("Unexpected token <");
        return corps;
      },
    };
  };
  return { fetchImpl, appels };
}

describe("poserQuestion", () => {
  test("envoie la question en JSON à /ask et renvoie la réponse", async () => {
    const corps = { reponse: "Oui [art. 3].", extraits: [] };
    const { fetchImpl, appels } = fauxFetch({ corps });
    assert.deepEqual(await poserQuestion("Puis-je ?", fetchImpl), corps);
    assert.equal(appels.length, 1);
    assert.equal(appels[0].url, "/ask");
    assert.equal(appels[0].options.method, "POST");
    assert.equal(appels[0].options.headers["Content-Type"], "application/json");
    assert.deepEqual(JSON.parse(appels[0].options.body), { question: "Puis-je ?" });
  });

  test("réseau coupé : message clair", async () => {
    const fetchImpl = async () => {
      throw new TypeError("Failed to fetch");
    };
    await assert.rejects(poserQuestion("q", fetchImpl), { message: MESSAGE_INJOIGNABLE });
  });

  test("erreur avec détail lisible (429, 503) : le détail est affiché", async () => {
    const detail = "Trop de questions d'affilée : réessayez dans une minute.";
    const { fetchImpl } = fauxFetch({ status: 429, corps: { detail } });
    await assert.rejects(poserQuestion("q", fetchImpl), { message: detail });
  });

  test("422 de FastAPI : message compréhensible au lieu de la liste technique", async () => {
    const { fetchImpl } = fauxFetch({ status: 422, corps: { detail: [{ loc: ["body"], msg: "x" }] } });
    await assert.rejects(poserQuestion("q", fetchImpl), { message: MESSAGE_INVALIDE });
  });

  test("erreur sans JSON (page HTML d'un proxy) : message générique avec le code", async () => {
    const { fetchImpl } = fauxFetch({ status: 502, json: false });
    await assert.rejects(poserQuestion("q", fetchImpl), { message: "Erreur 502. Réessayez dans un instant." });
  });

  test("erreur dont le détail n'est pas une phrase : message générique", async () => {
    const { fetchImpl } = fauxFetch({ status: 500, corps: { detail: { code: 1 } } });
    await assert.rejects(poserQuestion("q", fetchImpl), { message: "Erreur 500. Réessayez dans un instant." });
  });

  test("succès mais contenu inattendu : refusé avant d'atteindre l'affichage", async () => {
    for (const options of [{ json: false }, { corps: null }, { corps: "texte" }, { corps: { reponse: 42 } }]) {
      const { fetchImpl } = fauxFetch(options);
      await assert.rejects(poserQuestion("q", fetchImpl), { message: MESSAGE_INATTENDU }, JSON.stringify(options));
    }
  });
});
