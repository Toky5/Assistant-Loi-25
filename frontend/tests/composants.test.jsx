// Rendu des composants en HTML (sans navigateur) : structure, accessibilité, sécurité.
// Le comportement (clics, clavier, animations) est testé dans un vrai navigateur :
// voir tests/e2e/ à la racine du dépôt.
import assert from "node:assert/strict";
import { describe, test } from "node:test";
import { renderToStaticMarkup } from "react-dom/server";
import App, { EXEMPLES } from "../src/App.jsx";
import Echange from "../src/composants/Echange.jsx";
import Extraits from "../src/composants/Extraits.jsx";
import Formulaire from "../src/composants/Formulaire.jsx";
import Texte from "../src/composants/Texte.jsx";

const URL_91 = "https://www.legisquebec.gouv.qc.ca/fr/document/lc/P-39.1#se:91";
const URL_92_1 = "https://www.legisquebec.gouv.qc.ca/fr/document/lc/P-39.1#se:92_1";

const EXTRAITS = [
  { loi: "P-39.1", article: "91", citation: "art. 91", section: "Dispositions pénales", contenu: "Amende de 25 000 000 $.", url: URL_91 },
  { loi: "P-39.1", article: "92.1", citation: "art. 92.1", section: "", contenu: "Sanction.", url: URL_92_1 },
];

function donnees(changements = {}) {
  return {
    reponse: "L'amende peut atteindre **25 000 000 $** [art. 91, 92.1].",
    extraits: EXTRAITS,
    citations: [],
    citations_invalides: [],
    sans_citation: false,
    refus: false,
    fuite_prompt: false,
    duree_ms: 4234,
    ...changements,
  };
}

const rendu = (element) => renderToStaticMarkup(element);

describe("Texte", () => {
  const liens = new Map([["91", URL_91]]);

  test("une citation connue devient un lien LegisQuébec qui s'ouvre à part", () => {
    const html = rendu(<Texte texte="Voir [art. 91]." liens={liens} />);
    assert.match(html, /<a href="https:\/\/www\.legisquebec\.gouv\.qc\.ca\/[^"]+#se:91" target="_blank" rel="noopener noreferrer">art\. 91<\/a>/);
  });

  test("une citation absente des extraits reste du texte, sans lien", () => {
    const html = rendu(<Texte texte="Voir [art. 12]." liens={liens} />);
    assert.ok(html.includes("<span>art. 12</span>"));
    assert.ok(!html.includes("<a "));
  });

  test("un lien hors LegisQuébec n'est jamais rendu", () => {
    const html = rendu(<Texte texte="[art. 91]" liens={new Map([["91", "javascript:alert(1)"]])} />);
    assert.ok(!html.includes("javascript:"));
    assert.ok(!html.includes("<a "));
  });

  test("le HTML renvoyé par le modèle est affiché, pas exécuté", () => {
    const html = rendu(<Texte texte={'<img src=x onerror="alert(1)"><script>alert(2)</script>'} liens={liens} />);
    assert.ok(!html.includes("<img"));
    assert.ok(!html.includes("<script"));
    assert.ok(html.includes("&lt;img src=x onerror="));
  });

  test("paragraphes, gras et espaces insécables", () => {
    const html = rendu(<Texte texte={"Premier.\n\nSecond **25 000 $**."} liens={liens} />);
    assert.equal((html.match(/<p>/g) ?? []).length, 2);
    assert.ok(html.includes("<strong>25 000 $</strong>"));
  });
});

describe("Echange", () => {
  test("en attente : zone occupée et message d'attente annoncé", () => {
    const html = rendu(<Echange echange={{ id: 1, question: "Q ?", etat: "attente" }} />);
    assert.ok(html.includes('aria-busy="true"'));
    assert.match(html, /role="status"[^>]*>Recherche dans la loi/);
    assert.ok(!html.includes("Réponse rédigée"));
  });

  test("réponse : texte, citations liées, durée et extraits", () => {
    const html = rendu(<Echange echange={{ id: 1, question: "Quelle amende ?", etat: "ok", donnees: donnees() }} />);
    assert.ok(html.includes("<h2 class=\"question\">Quelle amende ?</h2>"));
    assert.ok(html.includes('aria-busy="false"'));
    assert.ok(html.includes(`href="${URL_91}"`));
    assert.ok(html.includes(`href="${URL_92_1}"`));
    assert.ok(html.includes("Réponse rédigée en 4,2 s"));
    assert.ok(html.includes("Voir les extraits consultés (2)"));
    assert.ok(!html.includes("alerte"));
    assert.ok(html.includes('class="fleche"'));
  });

  test("citations invalides et réponse sans citation : avertissements visibles", () => {
    const html = rendu(
      <Echange
        echange={{ id: 1, question: "Q", etat: "ok", donnees: donnees({ citations_invalides: ["12", "13"], sans_citation: true }) }}
      />,
    );
    assert.ok(html.includes("La réponse cite art. 12, art. 13, qui ne fait pas partie des extraits"));
    assert.ok(html.includes("ne cite aucun article"));
  });

  test("refus : style distinct et pas de volet d'extraits", () => {
    const refus = donnees({ reponse: "La loi ne répond pas à cette question.", extraits: [], refus: true });
    const html = rendu(<Echange echange={{ id: 1, question: "Q", etat: "ok", donnees: refus }} />);
    assert.ok(html.includes('class="reponse reponse-refus"'));
    assert.ok(!html.includes("extraits consultés"));
  });

  test("erreur : message annoncé aux lecteurs d'écran", () => {
    const html = rendu(<Echange echange={{ id: 1, question: "Q", etat: "erreur", erreur: "Service indisponible." }} />);
    assert.ok(html.includes('class="reponse reponse-erreur"'));
    assert.ok(html.includes('<p role="alert">Service indisponible.</p>'));
  });

  test("la question de l'utilisateur est affichée comme du texte", () => {
    const html = rendu(<Echange echange={{ id: 1, question: "<b>gras</b>", etat: "attente" }} />);
    assert.ok(html.includes("&lt;b&gt;gras&lt;/b&gt;"));
  });
});

describe("Extraits", () => {
  test("repliés au départ : bouton relié au panneau, contenu inerte", () => {
    const html = rendu(<Extraits extraits={EXTRAITS} />);
    const controle = html.match(/aria-controls="([^"]+)"/)[1];
    assert.ok(html.includes('aria-expanded="false"'));
    assert.ok(html.includes(`id="${controle}" class="panneau" inert=""`));
  });

  test("chaque extrait : titre lié, section si connue, contenu", () => {
    const html = rendu(<Extraits extraits={EXTRAITS} />);
    assert.ok(html.includes(`<a href="${URL_91}" target="_blank" rel="noopener noreferrer">P-39.1, art. 91</a>`));
    assert.ok(html.includes('<span class="section">Dispositions pénales</span>'));
    assert.equal((html.match(/class="section"/g) ?? []).length, 1); // section vide : rien
    assert.ok(html.includes("Amende de 25 000 000 $."));
  });

  test("lien d'extrait hors LegisQuébec : titre sans lien", () => {
    const html = rendu(<Extraits extraits={[{ ...EXTRAITS[0], url: "https://pirate.com/" }]} />);
    assert.ok(!html.includes("pirate.com"));
    assert.ok(html.includes("<span>P-39.1, art. 91</span>"));
  });

  test("aucun extrait : rien n'est affiché", () => {
    assert.equal(rendu(<Extraits extraits={[]} />), "");
  });
});

describe("Formulaire", () => {
  test("champ étiqueté, limité à 500 caractères, relié à l'aide", () => {
    const html = rendu(<Formulaire onEnvoyer={() => {}} occupe={false} />);
    assert.ok(html.includes('<label for="question">Votre question</label>'));
    assert.ok(html.includes('maxLength="500"'));
    const aide = html.match(/aria-describedby="([^"]+)"/)[1];
    assert.ok(html.includes(`id="${aide}" class="aide"`));
    assert.ok(html.includes("0 / 500"));
    assert.ok(html.includes(">Obtenir une réponse</button>"));
    assert.ok(!html.includes("aria-invalid"));
  });

  test("pendant une recherche : bouton désactivé et libellé changé", () => {
    const html = rendu(<Formulaire onEnvoyer={() => {}} occupe />);
    assert.match(html, /<button type="submit" disabled="">Recherche…<\/button>/);
  });
});

describe("App", () => {
  test("page complète : titre, formulaire, exemples, zone de réponses annoncée, avertissements", () => {
    const html = rendu(<App api={async () => ({})} />);
    assert.equal((html.match(/<h1>/g) ?? []).length, 1);
    for (const exemple of EXEMPLES) assert.ok(html.includes(exemple.replace("'", "&#x27;")), exemple);
    assert.ok(html.includes('aria-live="polite"'));
    assert.ok(html.includes("ne constituent pas un avis juridique"));
    assert.ok(html.includes("sans lien avec le gouvernement"));
    assert.ok(html.includes("Groq"));
  });
});
