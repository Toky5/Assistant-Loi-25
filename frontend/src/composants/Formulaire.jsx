import { useId, useState } from "react";
import { LONGUEUR_MAX, toucheEnvoie, validerQuestion } from "../lib/question.js";

/** Zone de question : Entrée envoie, Maj+Entrée va à la ligne. */
export default function Formulaire({ onEnvoyer, occupe }) {
  const [texte, setTexte] = useState("");
  const [erreur, setErreur] = useState("");
  const idAide = useId();
  const idErreur = useId();

  function envoyer() {
    // Pendant une recherche, on garde le texte : il n'est ni effacé ni envoyé.
    if (occupe) return;
    const resultat = validerQuestion(texte);
    if (resultat.erreur) {
      setErreur(resultat.erreur);
      return;
    }
    setErreur("");
    setTexte("");
    onEnvoyer(resultat.question);
  }

  return (
    <form
      className="formulaire"
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        envoyer();
      }}
    >
      <label htmlFor="question">Votre question</label>
      <textarea
        id="question"
        rows={3}
        maxLength={LONGUEUR_MAX}
        value={texte}
        aria-describedby={erreur ? `${idErreur} ${idAide}` : idAide}
        aria-invalid={erreur ? true : undefined}
        onChange={(e) => {
          setTexte(e.target.value);
          if (erreur) setErreur("");
        }}
        onKeyDown={(e) => {
          if (toucheEnvoie({ key: e.key, shiftKey: e.shiftKey, isComposing: e.nativeEvent.isComposing })) {
            e.preventDefault();
            envoyer();
          }
        }}
      />
      {erreur && (
        <p id={idErreur} className="erreur-champ" role="alert">
          {erreur}
        </p>
      )}
      <div className="actions">
        <p id={idAide} className="aide">
          N’y inscrivez aucun renseignement personnel.
        </p>
        <span className="compteur">
          {texte.length} / {LONGUEUR_MAX}
        </span>
        <button type="submit" disabled={occupe}>
          {occupe ? "Recherche…" : "Obtenir une réponse"}
        </button>
      </div>
    </form>
  );
}
