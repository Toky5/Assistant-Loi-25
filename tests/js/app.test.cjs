// Tests du code de la page (node --test tests/js) : affichage sûr de la réponse du modèle.
const test = require("node:test");
const assert = require("node:assert/strict");
const { echapper, insecables, lienSur, lierCitations, mettreEnForme, afficherExtraits } = require("../../app/static/app.js");

const URL_35 = "https://www.legisquebec.gouv.qc.ca/fr/document/lc/P-39.1#se:3_5";

test("échappe les cinq caractères dangereux", () => {
  assert.equal(echapper(`<a href="x" onclick='y'>&`), "&lt;a href=&quot;x&quot; onclick=&#39;y&#39;&gt;&amp;");
});

test("une balise renvoyée par le modèle ne s'exécute jamais", () => {
  const html = mettreEnForme("<img src=x onerror=alert(1)> [art. 3.5]", { "3.5": URL_35 });
  assert.ok(!html.includes("<img"));
  assert.ok(html.includes("&lt;img src=x onerror=alert(1)&gt;"));
});

test("seuls les liens LegisQuébec deviennent cliquables", () => {
  assert.equal(lienSur(URL_35), URL_35);
  assert.equal(lienSur("javascript:alert(1)"), null);
  assert.equal(lienSur("https://legisquebec.gouv.qc.ca.evil.example/"), null);
  assert.equal(lienSur(undefined), null);
  const html = lierCitations("[art. 3.5]", { "3.5": "javascript:alert(1)" });
  assert.ok(!html.includes("javascript:"));
  assert.ok(html.includes('<span class="cite">art.&nbsp;3.5</span>'));
});

test("citations simples, multiples et partielles", () => {
  const liens = { "3.5": URL_35, "3.7": "https://www.legisquebec.gouv.qc.ca/fr/document/lc/P-39.1#se:3_7" };
  const html = lierCitations("[art. 3.5 (2/2)] et [articles 3.5 et 3.7] et [art. 99]", liens);
  assert.equal((html.match(/<a class="cite"/g) || []).length, 3);
  assert.ok(html.includes('<span class="cite">art.&nbsp;99</span>'));
  assert.ok(!html.includes("2/2"));
});

test("les citations deviennent des références entre parenthèses", () => {
  const html = lierCitations("Aviser la Commission [art. 3.5]. Voir [art. 3.5, 99].", { "3.5": URL_35 });
  assert.ok(html.startsWith('Aviser la Commission (<a class="cite"'));
  assert.ok(html.endsWith(', <span class="cite">art.&nbsp;99</span>).'));
});

test("un crochet qui n'est pas une citation reste intact", () => {
  assert.equal(lierCitations("[artistique 3] et [1]", {}), "[artistique 3] et [1]");
});

test("gras et paragraphes", () => {
  assert.equal(mettreEnForme("**Important**\n\nSuite", {}), "<p><strong>Important</strong></p><p>Suite</p>");
});

test("les extraits sont échappés et leurs liens vérifiés", () => {
  const html = afficherExtraits([
    { loi: "P-39.1", citation: "art. 3.5", section: "<b>S</b>", contenu: "<script>x</script>", url: "javascript:x" },
  ]);
  assert.ok(!html.includes("<script>"));
  assert.ok(!html.includes("<b>"));
  assert.ok(!html.includes("javascript:"));
  assert.equal(afficherExtraits([]), "");
});

test("montants et pourcentages insécables", () => {
  assert.equal(insecables("25 000 000 $ ou 4 % et 1993"), "25&nbsp;000&nbsp;000&nbsp;$ ou 4&nbsp;% et 1993");
  assert.equal(insecables("article 3 5 fois"), "article 3 5 fois"); // pas un groupe de trois chiffres
  assert.ok(mettreEnForme("Amende de 10 000 000 $ [art. 91]", {}).includes("10&nbsp;000&nbsp;000&nbsp;$"));
});
