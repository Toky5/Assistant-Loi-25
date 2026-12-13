import { useReducer, useRef } from "react";
import Echange from "./composants/Echange.jsx";
import Formulaire from "./composants/Formulaire.jsx";
import { poserQuestion } from "./lib/api.js";
import { rechercheEnCours, reduireEchanges } from "./lib/echanges.js";

export const EXEMPLES = [
  "Un hacker a volé notre base de clients, on fait quoi ?",
  "Peut-on héberger nos données clients aux États-Unis ?",
  "Quelle est l’amende maximale ?",
  "What are the requirements for valid consent?",
];

/** `api` est remplaçable pour les tests ; par défaut, l'appel réel à /ask. */
export default function App({ api = poserQuestion }) {
  const [echanges, dispatch] = useReducer(reduireEchanges, []);
  const compteur = useRef(0);
  const occupe = rechercheEnCours(echanges);

  async function demander(question) {
    if (occupe) return;
    compteur.current += 1;
    const id = compteur.current;
    dispatch({ type: "question", id, question });
    try {
      dispatch({ type: "reponse", id, donnees: await api(question) });
    } catch (erreur) {
      dispatch({ type: "erreur", id, message: erreur.message });
    }
  }

  return (
    <div className="app">
      <header className="entete">
        <div className="colonne">
          <a className="nom" href="/">
            Assistant Loi 25
          </a>
        </div>
      </header>

      <main className="colonne">
        <div className="intro">
          <h1>Posez votre question sur la Loi 25</h1>
          <p className="chapeau">
            Les réponses viennent du texte de la loi sur la protection des renseignements personnels dans le secteur
            privé, avec les articles cités. Si la loi ne répond pas, l’assistant le dit.
          </p>
        </div>

        <div className="composer">
          <Formulaire onEnvoyer={demander} occupe={occupe} />

          <div className="exemples">
            <span>Exemples :</span>
            {EXEMPLES.map((exemple) => (
              <button key={exemple} type="button" disabled={occupe} onClick={() => demander(exemple)}>
                {exemple}
              </button>
            ))}
          </div>
        </div>

        <section className="fil" aria-label="Réponses" aria-live="polite">
          {echanges.map((e) => (
            <Echange key={e.id} echange={e} />
          ))}
        </section>
      </main>

      <footer className="pied">
        <div className="colonne">
          <p>Projet personnel, sans lien avec le gouvernement. Les réponses ne constituent pas un avis juridique.</p>
          <p>
            Votre question est transmise à Groq (États-Unis) pour rédiger la réponse ; ce site ne la conserve pas.
            Texte officiel : <a href="https://www.legisquebec.gouv.qc.ca/fr/document/lc/P-39.1">LegisQuébec</a>.
          </p>
        </div>
      </footer>
    </div>
  );
}
