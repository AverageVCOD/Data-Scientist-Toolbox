/* Historique des entraînements d'un modèle : on voit si le dernier est meilleur que le précédent.
   Utilisé par les pages de classification, de régression et d'architectures. */
(function () {
  const { esc, fr } = window.DST;
  const date = t => new Date(t * 1000).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' });
  const pc = x => x == null ? '–' : fr(100 * x, 1) + ' %';
  const pts = d => (d > 0 ? '+' : d < 0 ? '−' : '') + fr(Math.abs(100 * d), 1) + ' pts';

  /* Verdict classification : l'écart de réussite est comparé à la marge due au hasard du tirage
     (deux mesures sur n lignes de test ont chacune une incertitude d'environ √(p(1−p)/n)). */
  function verdictCls(nouv, ancien) {
    const p = (nouv.test_accuracy + ancien.test_accuracy) / 2;
    const marge = 1.96 * Math.sqrt(2 * p * (1 - p) / Math.max(1, Math.min(nouv.n_test, ancien.n_test)));
    const d = nouv.test_accuracy - ancien.test_accuracy;
    if (Math.abs(d) <= marge) return { cls: '', txt: `Équivalent au précédent : l'écart de réussite (${pts(d)}) est dans la marge due au hasard du tirage (environ ± ${fr(100 * marge, 1)} pts sur ${nouv.n_test} lignes de test).` };
    return d > 0 ? { cls: 'ok', txt: `Mieux que le précédent : ${pts(d)} de réussite sur le test, au-delà de la marge due au hasard (± ${fr(100 * marge, 1)} pts).` }
      : { cls: 'warn', txt: `Moins bien que le précédent : ${pts(d)} de réussite sur le test, au-delà de la marge due au hasard (± ${fr(100 * marge, 1)} pts).` };
  }

  function verdictReg(nouv, ancien) {
    const dr = nouv.rmse / ancien.rmse - 1, d2 = nouv.r2 - ancien.r2;
    const txt = `R² ${fr(nouv.r2, 3)} contre ${fr(ancien.r2, 3)} (${d2 >= 0 ? '+' : '−'}${fr(Math.abs(d2), 3)}) ; erreur typique ${dr <= 0 ? 'réduite' : 'augmentée'} de ${fr(Math.abs(100 * dr), 1)} %.`;
    if (Math.abs(dr) < 0.02) return { cls: '', txt: 'Équivalent au précédent. ' + txt };
    return dr < 0 ? { cls: 'ok', txt: 'Mieux que le précédent. ' + txt } : { cls: 'warn', txt: 'Moins bien que le précédent. ' + txt };
  }

  /* Groupes : la silhouette est comparée à un écart de 0,03, en dessous duquel la différence
     n'est pas parlante. */
  function verdictGrp(nouv, ancien) {
    const d = nouv.silhouette - ancien.silhouette;
    const txt = `Silhouette ${fr(nouv.silhouette, 3)} contre ${fr(ancien.silhouette, 3)}, avec ${nouv.k} groupes contre ${ancien.k}.`;
    if (Math.abs(d) < 0.03) return { cls: '', txt: 'Équivalent au précédent. ' + txt };
    return d > 0 ? { cls: 'ok', txt: 'Groupes plus nets que le précédent. ' + txt } : { cls: 'warn', txt: 'Groupes moins nets que le précédent. ' + txt };
  }

  function dessiner(zone, h, genre) {
    const e = h.entrees;
    if (!e.length) { zone.innerHTML = ''; return; }
    const cls = genre === 'cls', grp = genre === 'grp';
    const comparable = (a, b) => a && b && a.donnees === b.donnees && (grp || (cls ? a.decoupage === b.decoupage : a.part_test === b.part_test) && (cls || a.cible === b.cible));
    const prec = e[1], dernier = e[0];
    let verdict = '<p class="muted">Premier entraînement enregistré : les prochains seront comparés à celui-ci.</p>';
    if (prec) {
      if (!comparable(dernier, prec)) verdict = '<p class="muted">Le jeu de données, le découpage ou la cible ont changé depuis l\'entraînement précédent : les chiffres ne sont pas comparables.</p>';
      else { const v = (grp ? verdictGrp : cls ? verdictCls : verdictReg)(dernier, prec); verdict = `<div class="${v.cls === 'ok' ? 'tip' : v.cls === 'warn' ? 'alert' : 'hint'}">${esc(v.txt)}</div>`; }
    }
    const lignes = e.map((x, i) => {
      const autre = !comparable(x, dernier);
      const cellules = grp
        ? `<td>${x.k}${x.k_manuel ? ' (choisi)' : ''}</td><td>${x.silhouette == null ? '–' : fr(x.silhouette, 3)}</td><td>${x.stabilite == null ? '–' : fr(x.stabilite, 3)}</td><td>${x.lien || '–'}</td>`
        : cls
        ? `<td>${pc(x.test_accuracy)}</td><td>${fr(x.f1, 3)}</td><td>${x.auc == null ? '–' : fr(x.auc, 3)}</td><td>${pc(x.baseline)}</td>`
        : `<td>${fr(x.r2, 3)}</td><td>${fr(x.rmse, 4)}</td><td>${fr(x.mae, 4)}</td><td>${fr(x.rmse_reference, 4)}</td>`;
      return `<tr><td>${i === 0 ? '<b>dernier</b>' : '#' + (e.length - i)}</td><td class="small">${date(x.t)}</td>${cellules}`
        + `<td>${x.n_vars}</td><td class="small">${x.optuna ? 'Optuna' : ''}${autre ? ' ⚠ autres données ou découpage' : ''}</td></tr>`;
    }).join('');
    const tete = grp ? '<th>Groupes</th><th>Silhouette</th><th>Stabilité</th><th>Lien</th>' : cls ? '<th>Réussite (test)</th><th>F1</th><th>AUC</th><th>Réponse fixe</th>' : '<th>R² (test)</th><th>Erreur typique</th><th>Écart moyen</th><th>Si moyenne</th>';
    zone.innerHTML = `<div class="card"><h2 data-aide="historique">Historique des entraînements</h2>${verdict}`
      + `<div class="scroll" style="margin-top:10px"><table class="tbl"><tr><th>N°</th><th>Date</th>${tete}<th>Variables</th><th></th></tr>${lignes}</table></div>`
      + '<p class="muted small" style="margin:8px 0 0">Les derniers calculs sont gardés. ' + (grp ? 'Pas de test ici : les groupes sont jugés par la silhouette et la stabilité.' : 'Les chiffres sont mesurés sur les données de test ; une marge d\'incertitude due au tirage existe toujours.') + '</p></div>';
  }
  window.HISTO = { dessiner };
})();
