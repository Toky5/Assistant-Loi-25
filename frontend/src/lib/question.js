// Mêmes bornes que l'API (app/main.py) : 3 à 500 caractères.
export const LONGUEUR_MIN = 3;
export const LONGUEUR_MAX = 500;

/** Renvoie { question } prête à envoyer, ou { erreur } à afficher sous le champ. */
export function validerQuestion(texte) {
  const question = texte.trim();
  if (question.length < LONGUEUR_MIN) return { erreur: `Écrivez au moins ${LONGUEUR_MIN} caractères.` };
  return { question };
}

/**
 * Entrée envoie la question ; Maj+Entrée va à la ligne. Pendant une composition au
 * clavier (accents morts, saisie en japonais…), Entrée valide le caractère : on n'envoie pas.
 */
export function toucheEnvoie({ key, shiftKey, isComposing }) {
  return key === "Enter" && !shiftKey && !isComposing;
}
