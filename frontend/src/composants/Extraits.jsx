import { useId, useState } from "react";
import { lienSur } from "../lib/citations.js";
import { insecables } from "../lib/format.js";

/** Volet repliable des extraits de loi que le modèle a reçus. */
export default function Extraits({ extraits }) {
  const [ouvert, setOuvert] = useState(false);
  const idPanneau = useId();
  if (extraits.length === 0) return null;

  return (
    <div className="extraits">
      <button
        type="button"
        className="bascule"
        aria-expanded={ouvert}
        aria-controls={idPanneau}
        onClick={() => setOuvert((o) => !o)}
      >
        <svg className="chevron" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
          <path d="M6 3.5 10.5 8 6 12.5" fill="none" stroke="currentColor" strokeWidth="1.8" />
        </svg>
        {ouvert ? "Masquer" : "Voir"} les extraits consultés ({extraits.length})
      </button>
      {/* La hauteur s'anime en CSS ; « inert » retire le contenu replié du clavier et des lecteurs d'écran. */}
      <div id={idPanneau} className={ouvert ? "panneau ouvert" : "panneau"} inert={!ouvert}>
        <div className="panneau-interieur">
          {extraits.map((e) => {
            const url = lienSur(e.url);
            const titre = `${e.loi}, ${e.citation}`;
            return (
              <div className="extrait" key={`${e.article}-${e.citation}`}>
                {url ? (
                  <a href={url} target="_blank" rel="noopener noreferrer">
                    {titre}
                  </a>
                ) : (
                  <span>{titre}</span>
                )}
                {e.section && <span className="section">{e.section}</span>}
                <p>{insecables(e.contenu)}</p>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
