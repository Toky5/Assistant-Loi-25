export const MESSAGE_INJOIGNABLE = "Le service est injoignable. Vérifiez votre connexion et réessayez.";
export const MESSAGE_INVALIDE = "La question doit contenir entre 3 et 500 caractères.";
export const MESSAGE_INATTENDU = "Le service a renvoyé une réponse illisible. Réessayez dans un instant.";

/**
 * Envoie la question à l'API et renvoie sa réponse.
 * Lève une Error dont le message s'affiche tel quel à l'écran.
 * `fetchImpl` permet aux tests de remplacer le réseau.
 */
export async function poserQuestion(question, fetchImpl = globalThis.fetch) {
  let reponse;
  try {
    reponse = await fetchImpl("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
  } catch {
    throw new Error(MESSAGE_INJOIGNABLE);
  }

  let donnees = null;
  try {
    donnees = await reponse.json();
  } catch {
    // Pas du JSON (proxy en panne, page d'erreur HTML) : traité ci-dessous.
  }

  if (!reponse.ok) {
    // 422 : la validation de FastAPI renvoie une liste d'erreurs techniques, pas une phrase.
    if (reponse.status === 422) throw new Error(MESSAGE_INVALIDE);
    const detail = typeof donnees?.detail === "string" ? donnees.detail : null;
    throw new Error(detail ?? `Erreur ${reponse.status}. Réessayez dans un instant.`);
  }
  // Le contrat est vérifié ici, une fois : les composants peuvent ensuite s'y fier.
  if (donnees === null || typeof donnees !== "object" || typeof donnees.reponse !== "string") {
    throw new Error(MESSAGE_INATTENDU);
  }
  return donnees;
}
