// Découpe la réponse du modèle en morceaux typés (texte, gras, citation).
//
// Aucune balise HTML n'est jamais produite : les composants React affichent ces
// morceaux comme du texte, ce qui rend toute injection de code impossible, même si le
// modèle renvoie du HTML.

// Même grammaire que le serveur (rag/answer.py) :
// [art. 3.5], [art. 3.5 (2/2)], [art. 3.5, 3.7], [articles 3.5 et 3.7]
const CROCHETS = /\[\s*art(?:icles?|s)?\b\.?\s*([^\]]*)\]/gi;
const PARTIE = /\(\s*\d+\s*\/\s*\d+\s*\)/g;
const NUMERO = /\d+(?:\.\d+)*/g;
const GRAS = /\*\*(.+?)\*\*/g;

export const LEGISQUEBEC = "https://www.legisquebec.gouv.qc.ca/";

/** Seuls les liens vers LegisQuébec sont acceptés ; tout le reste (javascript:, autre site) est écarté. */
export function lienSur(url) {
  return typeof url === "string" && url.startsWith(LEGISQUEBEC) ? url : null;
}

/** Numéros d'articles d'un groupe entre crochets, sans les numéros de partie « (2/3) ». */
export function numerosCites(interieur) {
  return interieur.replace(PARTIE, " ").match(NUMERO) ?? [];
}

function texteEtGras(texte) {
  const morceaux = [];
  let dernier = 0;
  for (const m of texte.matchAll(GRAS)) {
    if (m.index > dernier) morceaux.push({ type: "texte", valeur: texte.slice(dernier, m.index) });
    morceaux.push({ type: "gras", valeur: m[1] });
    dernier = m.index + m[0].length;
  }
  if (dernier < texte.length) morceaux.push({ type: "texte", valeur: texte.slice(dernier) });
  return morceaux;
}

/** Une ligne -> liste de morceaux { type: "texte" | "gras" | "citation", ... }. */
export function segmenter(ligne) {
  const morceaux = [];
  let dernier = 0;
  for (const m of ligne.matchAll(CROCHETS)) {
    const numeros = numerosCites(m[1]);
    if (numeros.length === 0) continue; // « [art. ] » sans numéro reste du texte
    morceaux.push(...texteEtGras(ligne.slice(dernier, m.index)));
    morceaux.push({ type: "citation", numeros });
    dernier = m.index + m[0].length;
  }
  morceaux.push(...texteEtGras(ligne.slice(dernier)));
  return morceaux;
}

/** Texte complet -> paragraphes (lignes non vides), chacun découpé en morceaux. */
export function paragraphes(texte) {
  return texte
    .split(/\n+/)
    .map((ligne) => ligne.trim())
    .filter((ligne) => ligne.length > 0)
    .map(segmenter);
}
