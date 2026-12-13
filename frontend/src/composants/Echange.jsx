import { useMemo } from "react";
import { formaterDuree } from "../lib/format.js";
import Extraits from "./Extraits.jsx";
import Texte from "./Texte.jsx";

/** Flèche « sortie » en haut à droite de chaque réponse. Décorative : le titre suffit aux lecteurs d'écran. */
function Fleche() {
  return (
    <svg className="fleche" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d="M6 18 18 6M9 6h9v9" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="square" />
    </svg>
  );
}

function Chargement() {
  return (
    <p className="chargement" role="status">
      Recherche dans la loi
      <span className="points" aria-hidden="true">
        <span />
        <span />
        <span />
      </span>
    </p>
  );
}

/** Une question et sa réponse : en attente, reçue, ou en erreur. */
export default function Echange({ echange }) {
  const { question, etat, donnees, erreur } = echange;
  const liens = useMemo(() => new Map((donnees?.extraits ?? []).map((e) => [e.article, e.url])), [donnees]);

  let classes = "reponse";
  if (etat === "erreur") classes += " reponse-erreur";
  if (donnees?.refus) classes += " reponse-refus";

  const invalides = donnees?.citations_invalides ?? [];

  return (
    <article className="echange">
      <h2 className="question">{question}</h2>
      <div className={classes} aria-busy={etat === "attente"}>
        <Fleche />
        {etat === "attente" && <Chargement />}
        {etat === "erreur" && <p role="alert">{erreur}</p>}
        {etat === "ok" && (
          <>
            <Texte texte={donnees.reponse} liens={liens} />
            {invalides.length > 0 && (
              <p className="alerte">
                La réponse cite {invalides.map((a) => `art. ${a}`).join(", ")}, qui ne fait pas partie des extraits
                consultés. Vérifiez ce point dans le texte de loi.
              </p>
            )}
            {donnees.sans_citation && (
              <p className="alerte">Cette réponse ne cite aucun article : elle n’a pas pu être vérifiée.</p>
            )}
          </>
        )}
      </div>
      {etat === "ok" && (
        <div className="sous-reponse">
          <p className="meta">Réponse rédigée en {formaterDuree(donnees.duree_ms)}</p>
          <Extraits extraits={donnees.extraits ?? []} />
        </div>
      )}
    </article>
  );
}
