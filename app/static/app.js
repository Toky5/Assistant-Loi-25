"use strict";

// Même grammaire de citation que le serveur (rag/answer.py) :
// [art. 3.5], [art. 3.5 (2/2)], [art. 3.5, 3.7], [articles 3.5 et 3.7]
const CROCHETS = /\[\s*art(?:icles?|s)?\b\.?\s*([^\]]*)\]/gi;
const PARTIE = /\(\s*\d+\s*\/\s*\d+\s*\)/g;
const NUMERO = /\d+(?:\.\d+)*/g;
const LEGISQUEBEC = "https://www.legisquebec.gouv.qc.ca/";
// Flèche « sortie » en haut à droite de chaque réponse (décorative : le titre suffit aux lecteurs d'écran).
const FLECHE =
  '<svg class="fleche" viewBox="0 0 24 24" aria-hidden="true" focusable="false">' +
  '<path d="M6 18 18 6M9 6h9v9" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="square"/></svg>';

function echapper(texte) {
  return String(texte)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

// Typographie française : un montant ou un pourcentage ne se coupe jamais en fin de ligne
// (« 25 000 000 $ », « 4 % »). S'applique à du texte déjà échappé.
function insecables(html) {
  return html.replace(/(\d)[ \u202f](?=\d{3}(?!\d))/g, "$1&nbsp;").replace(/(\d) (?=[%$])/g, "$1&nbsp;");
}

// Seuls les liens vers LegisQuébec deviennent cliquables : une URL inattendue
// (javascript:, autre site) n'est jamais rendue.
function lienSur(url) {
  return typeof url === "string" && url.startsWith(LEGISQUEBEC) ? url : null;
}

// [art. 3.5] devient « (art. 3.5) », avec un lien vers l'article quand il fait partie des extraits.
function lierCitations(htmlEchappe, liens) {
  return htmlEchappe.replace(CROCHETS, (tout, interieur) => {
    const numeros = interieur.replace(PARTIE, " ").match(NUMERO) || [];
    if (!numeros.length) return tout;
    const references = numeros.map((n) => {
      const url = lienSur(liens[n]);
      return url
        ? `<a class="cite" href="${echapper(url)}" target="_blank" rel="noopener noreferrer">art.&nbsp;${n}</a>`
        : `<span class="cite">art.&nbsp;${n}</span>`;
    });
    return `(${references.join(", ")})`;
  });
}

// Le texte du modèle est échappé AVANT toute mise en forme : aucune balise venant de
// la réponse ne peut s'exécuter dans la page.
function mettreEnForme(texte, liens) {
  const html = lierCitations(insecables(echapper(texte)), liens).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  return html
    .split(/\n+/)
    .filter((l) => l.trim())
    .map((l) => `<p>${l}</p>`)
    .join("");
}

function afficherExtraits(extraits) {
  if (!extraits.length) return "";
  const items = extraits
    .map((e) => {
      const url = lienSur(e.url);
      const titre = `${echapper(e.loi)}, ${echapper(e.citation)}`;
      return `<div class="extrait">
        ${url ? `<a href="${echapper(url)}" target="_blank" rel="noopener noreferrer">${titre}</a>` : titre}
        ${e.section ? `<div class="sec">${echapper(e.section)}</div>` : ""}
        <p>${insecables(echapper(e.contenu))}</p>
      </div>`;
    })
    .join("");
  return `<details><summary>Voir les extraits de loi consultés (${extraits.length})</summary>${items}</details>`;
}

const EXEMPLES = [
  "Un hacker a volé notre base de clients, on fait quoi ?",
  "Peut-on héberger nos données clients aux États-Unis ?",
  "Quelle est l'amende maximale ?",
  "What are the requirements for valid consent?",
];

function demarrer() {
  const form = document.getElementById("form");
  const champ = document.getElementById("q");
  const bouton = document.getElementById("envoyer");
  const fil = document.getElementById("fil");

  for (const ex of EXEMPLES) {
    const li = document.createElement("li");
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = ex;
    b.addEventListener("click", () => {
      champ.value = ex;
      form.requestSubmit();
    });
    li.appendChild(b);
    document.getElementById("exemples").appendChild(li);
  }

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const question = champ.value.trim();
    if (question.length < 3) return;

    const bloc = document.createElement("article");
    bloc.className = "echange";
    bloc.innerHTML = `<h2 class="question">${echapper(question)}</h2>
      <div class="reponse">${FLECHE}<div class="contenu"><p class="chargement">Recherche dans la loi…</p></div></div>`;
    fil.prepend(bloc);
    bloc.scrollIntoView({ block: "nearest" });
    const cadre = bloc.querySelector(".reponse");
    const cible = bloc.querySelector(".contenu");

    bouton.disabled = true;
    champ.value = "";
    try {
      const r = await fetch("/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      });
      let data = null;
      try {
        data = await r.json();
      } catch {
        // Réponse non JSON (proxy en panne, page d'erreur) : message générique ci-dessous.
      }
      if (!r.ok || !data) {
        const detail = data && typeof data.detail === "string" ? data.detail : null;
        throw new Error(detail || `Erreur ${r.status}. Réessayez dans un instant.`);
      }

      const liens = Object.create(null);
      for (const e of data.extraits) liens[e.article] = e.url;
      cible.innerHTML = mettreEnForme(data.reponse, liens);
      if (data.refus) cadre.classList.add("refus");
      if (data.citations_invalides.length) {
        const liste = data.citations_invalides.map((a) => "art. " + echapper(a)).join(", ");
        cible.insertAdjacentHTML(
          "beforeend",
          `<div class="alerte">La réponse cite ${liste}, qui ne fait pas partie des extraits consultés. Vérifiez ce point dans le texte de loi.</div>`,
        );
      }
      if (data.sans_citation) {
        cible.insertAdjacentHTML(
          "beforeend",
          `<div class="alerte">Cette réponse ne cite aucun article : elle n’a pas pu être vérifiée.</div>`,
        );
      }
      const secondes = data.duree_ms / 1000;
      const duree =
        secondes < 1
          ? "moins d’une seconde"
          : `${secondes.toLocaleString("fr-CA", { maximumFractionDigits: 1 })}&nbsp;s`;
      cadre.insertAdjacentHTML("afterend", `<p class="meta">Réponse rédigée en ${duree}</p>${afficherExtraits(data.extraits)}`);
    } catch (e) {
      cadre.classList.add("erreur");
      cible.textContent = e.message || "Le service est injoignable. Vérifiez votre connexion et réessayez.";
    } finally {
      bouton.disabled = false;
      champ.focus();
    }
  });

  champ.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && !ev.shiftKey) {
      ev.preventDefault();
      form.requestSubmit();
    }
  });
}

if (typeof document !== "undefined") demarrer();
if (typeof module !== "undefined" && module.exports) {
  module.exports = { echapper, insecables, lienSur, lierCitations, mettreEnForme, afficherExtraits };
}
