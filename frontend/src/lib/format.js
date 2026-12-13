const ESPACE_INSECABLE = " ";

/**
 * Typographie française : un montant ou un pourcentage ne se coupe jamais en fin de
 * ligne (« 25 000 000 $ », « 4 % »). Les espaces concernées deviennent insécables.
 */
export function insecables(texte) {
  return texte
    .replace(/(\d)[  ](?=\d{3}(?!\d))/g, `$1${ESPACE_INSECABLE}`)
    .replace(/(\d) (?=[%$])/g, `$1${ESPACE_INSECABLE}`);
}

/** Durée lisible : « moins d’une seconde » ou « 4,2 s ». */
export function formaterDuree(ms) {
  const secondes = ms / 1000;
  if (secondes < 1) return "moins d’une seconde";
  return `${secondes.toLocaleString("fr-CA", { maximumFractionDigits: 1 })}${ESPACE_INSECABLE}s`;
}
