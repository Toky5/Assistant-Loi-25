/**
 * Liste des échanges (question + réponse), la plus récente en premier.
 * Fonction pure utilisée par useReducer : chaque transition se teste sans navigateur.
 */
export function reduireEchanges(echanges, action) {
  switch (action.type) {
    case "question":
      return [{ id: action.id, question: action.question, etat: "attente" }, ...echanges];
    case "reponse":
      return echanges.map((e) => (e.id === action.id ? { ...e, etat: "ok", donnees: action.donnees } : e));
    case "erreur":
      return echanges.map((e) => (e.id === action.id ? { ...e, etat: "erreur", erreur: action.message } : e));
    default:
      throw new Error(`Action inconnue : ${action.type}`);
  }
}

/** Une recherche est en cours tant qu'un échange attend sa réponse. */
export const rechercheEnCours = (echanges) => echanges.some((e) => e.etat === "attente");
