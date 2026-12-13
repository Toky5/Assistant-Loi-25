import { Fragment } from "react";
import { lienSur, paragraphes } from "../lib/citations.js";
import { insecables } from "../lib/format.js";

/** « (art. 91, art. 92.1) » : chaque article est un lien s'il fait partie des extraits consultés. */
function Citation({ numeros, liens }) {
  return (
    <span className="citation">
      (
      {numeros.map((numero, i) => {
        const url = lienSur(liens.get(numero));
        return (
          <Fragment key={numero}>
            {i > 0 && ", "}
            {url ? (
              <a href={url} target="_blank" rel="noopener noreferrer">
                art.&nbsp;{numero}
              </a>
            ) : (
              <span>art.&nbsp;{numero}</span>
            )}
          </Fragment>
        );
      })}
      )
    </span>
  );
}

/** Affiche la réponse du modèle : paragraphes, gras et citations, toujours comme du texte. */
export default function Texte({ texte, liens }) {
  return paragraphes(texte).map((morceaux, i) => (
    <p key={i}>
      {morceaux.map((m, j) => {
        if (m.type === "citation") return <Citation key={j} numeros={m.numeros} liens={liens} />;
        if (m.type === "gras") return <strong key={j}>{insecables(m.valeur)}</strong>;
        return <Fragment key={j}>{insecables(m.valeur)}</Fragment>;
      })}
    </p>
  ));
}
