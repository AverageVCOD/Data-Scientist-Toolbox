/* Dessins et résultats partagés par les pages MLP et Architectures.
   Tout est tracé en SVG/HTML local, à partir des valeurs réelles du réseau entraîné (S10). */
(function () {
  const { api, post, esc, fr } = window.DST;
  const pc = x => fr(100 * x, 1) + ' %';
  const fig = svg => `<figure class="fig" style="max-width:none">${(svg.match(/aria-label="([^"]*)"/) || [])[1] ? `<div class="figtitre">${svg.match(/aria-label="([^"]*)"/)[1]}</div>` : ''}${svg}<figcaption class="figdl">Télécharger : <button class="btn sm" data-dl="svg">SVG</button> <button class="btn sm" data-dl="png">PNG</button></figcaption></figure>`;
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const court = (t, n) => { t = String(t); return t.length > n ? t.slice(0, n - 1) + '…' : t; };
  const ACT = { relu: 'ReLU', tanh: 'tanh', sigmoid: 'sigmoïde', gelu: 'GELU', leaky: 'Leaky ReLU', linear: 'linéaire' };

  /* ---------- Courbes ---------- */
  function ligne(series, o) {
    o = o || {};
    const W = 460, H = 220, L = 46, R = 12, T = 14, B = 34;
    const pts = series.flatMap(s => s.pts);
    if (!pts.length) return '<p class="muted small">Pas encore de points à tracer.</p>';
    const x0 = o.x0 != null ? o.x0 : Math.min(...pts.map(p => p[0])), x1 = Math.max(...pts.map(p => p[0]), x0 + 1e-9);
    let y0 = o.y0 != null ? o.y0 : Math.min(...pts.map(p => p[1])), y1 = o.y1 != null ? o.y1 : Math.max(...pts.map(p => p[1]));
    if (y1 - y0 < 1e-9) y1 = y0 + 1;
    const X = x => L + (x - x0) / (x1 - x0 || 1) * (W - L - R), Y = y => H - B - (y - y0) / (y1 - y0) * (H - T - B);
    let g = '';
    for (let i = 0; i <= 4; i++) {
      const v = y0 + (y1 - y0) * i / 4;
      g += `<line x1="${L}" x2="${W - R}" y1="${Y(v)}" y2="${Y(v)}" stroke="#e9e8e4"/>`
        + `<text x="${L - 6}" y="${Y(v) + 4}" text-anchor="end" font-size="12" fill="#6b6e72">${o.pct ? fr(100 * v) + ' %' : fr(v, v < 10 ? 2 : 0)}</text>`;
    }
    for (let i = 0; i <= 4; i++) {
      const v = x0 + (x1 - x0) * i / 4;
      g += `<text x="${X(v)}" y="${H - B + 16}" text-anchor="middle" font-size="12" fill="#6b6e72">${fr(v)}</text>`;
    }
    g += `<text x="${(L + W - R) / 2}" y="${H - 4}" text-anchor="middle" font-size="12" fill="#6b6e72">${esc(o.x || '')}</text>`;
    const traces = series.map(s => `<polyline fill="none" stroke="${s.couleur}" stroke-width="2" ${s.tirets ? 'stroke-dasharray="5 4"' : ''} points="${s.pts.map(p => X(p[0]).toFixed(1) + ',' + Y(p[1]).toFixed(1)).join(' ')}"/>`).join('');
    const leg = series.map(s => `<span style="color:${s.couleur}">━ ${esc(s.nom)}</span>`).join(' &nbsp; ');
    return `<div class="gtitre"><b>${esc(o.titre || '')}</b> <span class="small">${leg}</span></div>`
      + fig(`<svg viewBox="0 0 ${W} ${H}" class="graph" role="img" aria-label="${esc(o.titre || 'Courbe')}">${g}${traces}</svg>`);
  }

  function courbes(cs, jeu) {
    jeu = jeu || 'validation';
    if (!cs || !cs.length) return '';
    const s = (cle, nom, couleur, tirets) => ({ nom, couleur, tirets, pts: cs.map(c => [c.epoch, c[cle]]) });
    return `<div class="grid g2"><div>${ligne([s('train_loss', 'entraînement', '#242424'), s('val_loss', jeu, '#e9872c')],
      { titre: 'Erreur du modèle (plus bas = mieux)', x: 'passages (époques)', y0: 0 })}</div>`
      + `<div>${ligne([s('train_acc', 'entraînement', '#242424'), s('val_acc', jeu, '#e9872c')],
        { titre: 'Bonnes réponses (plus haut = mieux)', x: 'passages (époques)', pct: true, y0: 0, y1: 1 })}</div></div>`;
  }

  /* ---------- Réseau de neurones ---------- */
  function teinte(n) {                       // n entre -1 et 1 : orange si positif, ardoise si négatif
    const a = (0.12 + 0.88 * Math.abs(n)).toFixed(2);
    return n >= 0 ? `rgba(233,135,44,${a})` : `rgba(88,104,128,${a})`;
  }

  function reseau(viz, ex, o) {
    o = o || {};
    const W = viz.W || [], noms = viz.noms || [], classes = viz.classes || [];
    const tailles = [noms.length].concat(W.map(m => (m[0] || []).length));
    const maxN = Math.max(...tailles, 2);
    const largeur = 780, haut = Math.max(240, maxN * 27 + 44);
    const gauche = 200, droite = 190;
    const xs = tailles.map((_, i) => gauche + i * (largeur - gauche - droite) / Math.max(1, tailles.length - 1));
    const y = (c, i) => haut / 2 + (i - (tailles[c] - 1) / 2) * 27;
    const e = ex != null && viz.echantillons ? viz.echantillons[ex] : null;
    let arcs = '', noeuds = '', textes = '';
    W.forEach((m, l) => {
      const mx = Math.max(1e-9, ...m.flat().map(Math.abs));
      m.forEach((ligneM, i) => ligneM.forEach((w, j) => {
        if (Math.abs(w) < 0.15 * mx) return;
        arcs += `<line x1="${xs[l]}" y1="${y(l, i)}" x2="${xs[l + 1]}" y2="${y(l + 1, j)}" stroke="${w >= 0 ? '#e9872c' : '#586880'}" stroke-opacity=".5" stroke-width="${(0.4 + 2.4 * Math.abs(w) / mx).toFixed(2)}"/>`;
      }));
    });
    tailles.forEach((n, c) => {
      const vals = e ? (c === 0 ? e.entrees : c === tailles.length - 1 ? e.proba : e.acts[c - 1]) : null;
      const mx = vals && c > 0 && c < tailles.length - 1 ? Math.max(1e-9, ...vals.map(Math.abs)) : 1;
      for (let i = 0; i < n; i++) {
        let v = vals ? vals[i] : null, fond = '#f0f0ed', titre = '';
        if (v != null) {
          fond = teinte(c === 0 ? clamp(v / 3, -1, 1) : c === tailles.length - 1 ? clamp(v, 0, 1) : clamp(v / mx, -1, 1));
          titre = c === tailles.length - 1 ? pc(v) : fr(v, 2);
        }
        noeuds += `<circle data-int="1" cx="${xs[c]}" cy="${y(c, i)}" r="9" fill="${fond}" stroke="#bdbab2"><title>${esc(titre)}</title></circle>`;
        if (c === 0) textes += `<text x="${xs[0] - 15}" y="${y(0, i) + 4}" text-anchor="end" font-size="12" fill="#242424">${esc(court(noms[i], 28))}${v != null ? ' · ' + fr(v, 1) : ''}</text>`;
        if (c === tailles.length - 1) {
          const vrai = e && classes[i] != null && e.vrai === i, pred = e && e.pred === i;
          textes += `<text x="${xs[c] + 15}" y="${y(c, i) + 4}" font-size="12" font-weight="${pred || vrai ? 700 : 400}" fill="#242424">${esc(court(classes[i], 16))}${v != null ? ' · ' + pc(v) : ''}${vrai ? ' ✓ réel' : ''}</text>`;
        }
      }
    });
    const entetes = [`Entrées`].concat((viz.couches || []).map((k, i) => `Couche ${i + 1} · ${ACT[k.act] || k.act}`), ['Sorties'])
      .map((t, c) => `<text x="${xs[c]}" y="14" text-anchor="middle" font-size="12" font-weight="700" fill="#6b6e72">${esc(t)}</text>`).join('');
    const notes = [];
    if (viz.n_entrees > noms.length) notes.push(`${noms.length} entrées sur ${viz.n_entrees} (les plus liées à la cible)`);
    (viz.couches || []).forEach((k, i) => { if (k.n > tailles[i + 1]) notes.push(`couche ${i + 1} : ${tailles[i + 1]} neurones sur ${k.n}`); });
    if (viz.n_classes > classes.length) notes.push(`${classes.length} classes sur ${viz.n_classes}`);
    return fig(`<svg viewBox="0 0 ${largeur} ${haut}" class="reseau" role="img" aria-label="Schéma du réseau de neurones">${entetes}${arcs}${noeuds}${textes}</svg>`)
      + `<p class="small muted">Chaque trait est un poids réel du réseau : <b style="color:#bd681b">orange</b> = renforce, <b style="color:#586880">gris-bleu</b> = freine, plus épais = plus d'influence.`
      + (e ? ' Les cercles montrent l\'activation réelle des neurones pour l\'exemple choisi.' : '')
      + (notes.length ? ` Affichage limité : ${notes.join(' ; ')}.` : '') + '</p>';
  }

  /* ---------- Tableaux de résultats ---------- */
  function matrice(conf, classes) {
    const max = Math.max(1, ...conf.flat());
    const l = classes.slice(0, 20);
    let h = '<div class="scroll"><table class="tbl mat"><tr><th>vrai ↓ / prédit →</th>' + l.map(c => `<th>${esc(court(c, 12))}</th>`).join('') + '</tr>';
    conf.slice(0, 20).forEach((ligneC, i) => {
      h += `<tr><th>${esc(court(classes[i], 14))}</th>` + ligneC.slice(0, 20).map((v, j) =>
        `<td style="background:${i === j ? `rgba(67,132,103,${(0.08 + 0.6 * v / max).toFixed(2)})` : v ? `rgba(189,102,89,${(0.08 + 0.6 * v / max).toFixed(2)})` : 'transparent'}">${v}</td>`).join('') + '</tr>';
    });
    return h + '</table></div>' + (classes.length > 20 ? '<p class="small muted">Seules les 20 premières classes sont affichées.</p>' : '');
  }

  function parClasse(res, jeu) {
    return '<div class="scroll"><table class="tbl"><tr><th>Classe</th><th>Précision</th><th>Rappel</th><th>F1</th><th>Lignes</th></tr>'
      + res[jeu].par_classe.map((c, i) => `<tr><td>${esc(res.classes[i])}</td><td>${pc(c.precision)}</td><td>${pc(c.rappel)}</td><td>${pc(c.f1)}</td><td>${c.support}</td></tr>`).join('') + '</table></div>'
      + '<p class="small muted">Précision : quand le modèle annonce cette classe, il a raison dans ce pourcentage de cas. Rappel : part des vraies lignes de cette classe qu\'il retrouve. F1 : compromis des deux.</p>';
  }

  const stat = (v, l, cls) => `<div class="stat ${cls || ''}"><b>${v}</b><span>${l}</span></div>`;
  const NIV = { ok: ['ok', 'Bien'], warn: ['warn', 'À regarder'], bad: ['bad', 'Problème'] };
  const diag = ds => ds.map(d => `<div class="kv"><span class="pill ${NIV[d.niveau][0]}">${NIV[d.niveau][1]}</span><span style="flex:1">${esc(d.texte)}</span></div>`).join('');

  const nombre = v => Number.isInteger(v) ? fr(v, 0) : Math.abs(v) < 0.001 ? v.toExponential(0).replace('e', ' × 10^') : fr(v, 4);

  function essaisOptuna(o) {
    if (!o) return '';
    if (!o.disponible) return '<p class="small muted" style="margin:10px 0 0">Optuna n\'est pas installé : DST a utilisé les réglages usuels.</p>';
    if (o.echec) return '<p class="small muted" style="margin:10px 0 0">La recherche Optuna n\'a rien donné : DST a utilisé les réglages usuels.</p>';
    const gain = o.score - o.depart;
    return `<div class="tip" style="margin-top:12px"><b>Réglages cherchés par Optuna.</b> ${o.faits} essai${o.faits > 1 ? 's' : ''} (budget : ${o.budget.essais} essais ou ${o.budget.secondes} s${o.budget.demande && (o.budget.demande[0] !== o.budget.essais || o.budget.demande[1] !== o.budget.secondes) ? `, adapté au réseau à partir du réglage ${o.budget.demande[0]} essais / ${o.budget.demande[1]} s` : ''}${o.arret === 'temps' ? ', arrêté par le temps' : ''}). Critère : ${esc(o.critere)}${o.echantillon ? `, sur un échantillon de ${fr(o.echantillon)} lignes` : ''}.`
      + ` Le premier essai est toujours les réglages usuels (F1 ${fr(o.depart, 3)}) ; le meilleur est l'essai n° ${o.meilleur} (F1 ${fr(o.score, 3)}${gain > 0.0005 ? ', soit +' + fr(gain, 3) : ', pas mieux que les réglages usuels'}). Le jeu de test n'a pas servi à choisir.</div>`
      + `<details style="margin-top:8px"><summary class="small">Voir les ${o.faits} essais</summary><div class="scroll"><table class="tbl"><tr><th>Essai</th><th>Réglages essayés</th><th>F1</th></tr>`
      + o.essais.map(e => `<tr class="${e.n === o.meilleur ? 'best' : ''}"><td>${e.n}${e.n === 1 ? ' (usuels)' : ''}${e.n === o.meilleur ? ' ★' : ''}</td><td class="small">${e.reglages.map(l => esc(l[0]) + ' : <b>' + esc(nombre(l[1])) + '</b>').join(' · ')}</td><td>${fr(e.score, 3)}</td></tr>`).join('')
      + '</table></div></details>'
      + (VIZ_REPRENDRE ? '<p class="adv" style="margin:10px 0 0"><button class="btn sm" data-reprendre>Reprendre ces réglages à la main</button> <span class="small muted">passe en réglage manuel avec ces valeurs, que tu peux ensuite modifier</span></p>' : '');
  }

  /* Le bouton « reprendre à la main » n'existe que sur la page d'un modèle */
  const VIZ_REPRENDRE = location.pathname.endsWith('modele.html');

  function reglagesTxt(r) {
    const par = r.optuna && r.optuna.essais ? 'cherchés par Optuna' : null;
    if (r.liste) {
      return `<div class="kv"><span>Réglages</span><b>${par || (r.auto ? 'usuels de la méthode' : 'choisis par toi')}</b></div>`
        + r.liste.map(l => `<div class="kv"><span>${esc(l[0])}</span><b>${esc(nombre(l[1]))}</b></div>`).join('')
        + `<div class="kv adv"><span>Graine aléatoire</span><b>${r.graine}</b></div>` + essaisOptuna(r.optuna);
    }
    const couches = r.hidden.map(h => `${h.n} neurones (${ACT[h.act] || h.act})`).join(' → ');
    return `<div class="kv"><span>Réglages</span><b>${par || (r.auto ? 'recommandés par DST' : 'choisis par toi')}</b></div>`
      + `<div class="kv"><span>Couches cachées</span><b>${esc(couches)}</b></div>`
      + `<div class="kv"><span>Passages (époques)</span><b>${r.epochs}</b></div>`
      + `<div class="kv"><span>Taille des paquets</span><b>${r.batch}</b></div>`
      + `<div class="kv adv"><span>Vitesse d'apprentissage</span><b>${fr(r.lr, 4)}</b></div>`
      + `<div class="kv adv"><span>Dropout · Régularisation L2</span><b>${fr(r.dropout, 2)} · ${fr(r.l2, 5)}</b></div>`
      + `<div class="kv adv"><span>Graine aléatoire</span><b>${r.graine}</b></div>` + essaisOptuna(r.optuna);
  }

  function exemplesOptions(viz) {
    return (viz.echantillons || []).map((e, i) => `<option value="${i}">Exemple ${i + 1} — réel : ${esc(viz.classes[e.vrai] != null ? viz.classes[e.vrai] : '…')} · prédit : ${esc(viz.classes[e.pred] != null ? viz.classes[e.pred] : '…')}${e.vrai === e.pred ? ' ✓' : ' ✗'}</option>`).join('');
  }

  /* ---------- Résultat complet d'un modèle, en onglets ---------- */
  function resultat(zone, res) {
    const v = res.val, t = res.test, b = res.baseline, tt = res.decoupage === 'tt';
    const jeuNom = tt ? 'test' : 'validation';
    const parfait = t.accuracy >= 0.99 ? `<div class="alert" style="margin-top:10px"><b>Score presque parfait : à vérifier avant de s'en réjouir.</b> <span class="small">Cela arrive sur des jeux simples ou fabriqués, mais aussi quand une variable contient déjà la réponse (copie de la cible, mesure prise après coup) ou que des lignes en double se retrouvent à la fois en entraînement et en test. Regarde l'importance des variables et l'onglet Vérification (doublons).</span></div>` : '';
    const synth = `<div class="card"><h2>En clair</h2><p style="margin:6px 0 0">${esc(res.verdict)}</p>${parfait}`
      + `<div class="stats">${stat(pc(t.accuracy), 'bonnes réponses sur le test : la note à retenir')}${stat(pc(b.accuracy), 'si on répondait toujours « ' + esc(b.classe) + ' »', 'warn')}`
      + (tt ? '' : stat(pc(v.accuracy), 'bonnes réponses (validation)')) + (v.auc != null ? stat(fr(v.auc, 3), 'AUC (' + jeuNom + ')') : '')
      + `${stat(fr(v.f1, 3), 'F1 moyen (' + jeuNom + ')')}</div>`
      + `<p class="small muted" style="margin:10px 0 0">` + (tt
        ? 'Le jeu de test n\'a servi qu\'à mesurer le modèle, jamais à l\'entraîner. Il est aussi dessiné dans les courbes : c\'est sans conséquence tant que tu ne t\'en sers pas pour choisir entre plusieurs réglages. Pour cela, le mode avancé propose un jeu de validation.'
        : 'Le test n\'a été regardé qu\'une fois, à la fin : c\'est la note à retenir. La validation a servi à suivre l\'apprentissage.') + `</p></div>`
      + `<div class="card"><h2 data-aide="avis-dst">Ce que DST en pense</h2>${diag(res.diagnostics)}<p class="small muted" style="margin:10px 0 0">Ces avis viennent de règles simples appliquées aux courbes : ce sont des pistes, pas des vérités.</p></div>`
      + (res.courbes.length ? `<div class="card">${courbes(res.courbes, jeuNom)}</div>` : '')
      + `<div class="card"><h2 data-aide="reglages">Réglages utilisés</h2>${reglagesTxt(res.reglages)}</div>`;
    const det = `<div class="card"><div class="row"><h2>Détail des erreurs</h2><span class="sp"></span>` + (tt ? '' : `<div class="seg" id="segJeu"><button data-j="val" class="on">Validation</button><button data-j="test">Test</button></div>`) + `</div>`
      + `<div id="detJeu"></div></div>`;
    const reseauTab = res.viz ? `<div class="card"><h2 data-aide="reseau-neurones">Dans la tête du réseau</h2><p class="muted small">Choisis un exemple (jeu de ${jeuNom}) : tu vois ce que chaque neurone « ressent » et ce que le réseau en conclut.</p>`
      + `<select class="sel" id="selEx">${exemplesOptions(res.viz)}</select><div id="dessin" style="margin-top:12px"></div></div>` : '';
    const donn = `<div class="card"><h2 data-aide="preparation-donnees">Comment les données ont été préparées</h2><p class="muted small">Ces transformations sont automatiques et ne modifient jamais ton fichier. Elles sont apprises sur l'entraînement seulement. DST ne comble aucune valeur manquante : les lignes incomplètes sont ignorées.</p>`
      + `<div class="scroll"><table class="tbl"><tr><th>Variable</th><th>Type</th><th>Traitement</th></tr>${res.entrees.variables.map(x => `<tr><td>${esc(x.col)}</td><td>${esc(x.type)}</td><td>${esc(x.traitement)}</td></tr>`).join('')}</table></div>`
      + (res.entrees.amont.length ? `<p style="margin-top:10px">Ce modèle reçoit aussi les prédictions de : ${res.entrees.amont.map(a => '<b>' + esc(a.nom) + '</b>').join(', ')} (calculées « hors-plis » : chaque ligne est prédite par un modèle qui ne l'a pas vue).</p>` : '')
      + `<div class="stats"><div class="stat"><b>${res.entrees.n}</b><span>entrées du réseau</span></div><div class="stat"><b>${res.n.train} / ${tt ? '' : res.n.val + ' / '}${res.n.test}</b><span>lignes entraînement / ${tt ? 'test' : 'validation / test'}</span></div>`
      + DST.perte(res.n.cible_vide + res.n.incompletes, res.n.total) + (res.n.cible_vide ? `<div class="stat warn"><b>${res.n.cible_vide}</b><span>lignes sans cible, écartées</span></div>` : '')
      + (res.n.incompletes ? `<div class="stat warn"><b>${res.n.incompletes}</b><span>lignes avec une valeur manquante, ignorées</span></div>` : '') + `</div>`
      + (res.partiel ? '<div class="tip">Le fichier est très gros : seule une partie a été utilisée.</div>' : '') + `</div>`;
    const onglets = [['synth', 'Synthèse', synth], ['det', 'Détail', det]].concat(res.viz ? [['res', 'Le réseau', reseauTab]] : [], [['don', 'Données utilisées', donn]]);
    zone.innerHTML = `<div class="tabs">${onglets.map((o, i) => `<button data-t="${o[0]}" class="${i ? '' : 'on'}">${o[1]}</button>`).join('')}</div>`
      + onglets.map((o, i) => `<section class="tabpane ${i ? '' : 'on'}" data-p="${o[0]}">${o[2]}</section>`).join('');
    zone.querySelector('.tabs').onclick = ev => {
      const bt = ev.target.closest('button'); if (!bt) return;
      zone.querySelectorAll('.tabs button').forEach(x => x.classList.toggle('on', x === bt));
      zone.querySelectorAll('.tabpane').forEach(p => p.classList.toggle('on', p.dataset.p === bt.dataset.t));
    };
    const jeu = j => {
      zone.querySelectorAll('#segJeu button').forEach(x => x.classList.toggle('on', x.dataset.j === j));
      const m = res[j];
      let h = `<div class="stats">${stat(pc(m.accuracy), 'bonnes réponses')}${stat(pc(m.precision), 'précision moyenne')}${stat(pc(m.recall), 'rappel moyen')}${stat(fr(m.f1, 3), 'F1 moyen')}${m.auc != null ? stat(fr(m.auc, 3), 'AUC') : ''}</div>`
        + `<h3 style="margin-top:16px" data-aide="matrice-confusion">Matrice de confusion</h3><p class="small muted">Chaque ligne est une vraie classe ; la diagonale (vert) compte les bonnes réponses, le reste (rouge) les confusions.</p>${matrice(m.confusion, res.classes)}`
        + `<h3 style="margin-top:16px" data-aide="precision-rappel">Par classe</h3>${parClasse(res, j)}`;
      if (m.roc) h += `<h3 style="margin-top:16px" data-aide="roc">Courbe ROC (classe « ${esc(res.classes[res.positive])} »)</h3>${ligne([{ nom: 'modèle', couleur: '#e9872c', pts: m.roc }, { nom: 'hasard', couleur: '#bdbab2', tirets: true, pts: [[0, 0], [1, 1]] }], { titre: 'Plus la courbe monte vite, mieux c\'est', x: 'fausses alertes', y0: 0, y1: 1, x0: 0 })}`;
      zone.querySelector('#detJeu').innerHTML = h;
    };
    const sj = zone.querySelector('#segJeu');
    if (sj) sj.onclick = ev => { const bt = ev.target.closest('button'); if (bt) jeu(bt.dataset.j); };
    jeu(tt ? 'test' : 'val');
    const sel = zone.querySelector('#selEx');
    if (sel) {
      const dessiner = () => { zone.querySelector('#dessin').innerHTML = reseau(res.viz, +sel.value); };
      sel.onchange = dessiner; dessiner();
    }
  }

  /* ---------- Réglage du découpage des données (mode avancé) ---------- */
  async function decoupage(zone) {
    const { decoupage: d } = await api('/api/decoupage');
    const pc = x => Math.round(x * 100);
    zone.innerHTML = `<p class="small muted" style="margin:0">Découpage du projet : entraînement ${pc(d.train)} %`
      + (d.val ? ` · validation ${pc(d.val)} %` : '') + ` · test ${pc(d.test)} %`
      + `<span class="adv"> · graine ${d.graine}</span>. Il se règle une fois pour tous les modèles, dans <a href="decoupage.html">Données › Découpage</a>.</p>`;
  }

  /* ---------- Entraînement en direct ---------- */
  const pause = ms => new Promise(r => setTimeout(r, ms));
  let suiviActif = 0;

  async function suivre(zone, fiche, fin) {
    const mon = ++suiviActif;
    zone.hidden = false;
    zone.innerHTML = `<div class="card ready"><div class="row"><h2 id="lvTitre"><span class="spin"></span>Entraînement en cours…</h2><span class="sp"></span>`
      + `<button class="btn sm" id="lvStop">Arrêter</button></div><div class="progress" style="max-width:none;margin:10px 0 4px"><i id="lvBarre"></i></div>`
      + `<p class="small muted" id="lvEtat">Démarrage…</p><div id="lvReseau"></div><div id="lvCourbes"></div></div>`;
    const el = id => zone.querySelector(id);
    el('#lvStop').onclick = () => post('/api/taches/' + encodeURIComponent(fiche.id) + '/arreter').catch(() => {});
    let dernier = null;
    while (mon === suiviActif) {
      let t, live;
      try { [t, live] = await Promise.all([api('/api/taches/' + encodeURIComponent(fiche.id)), api('/api/live')]); }
      catch (e) { el('#lvEtat').textContent = e.message; await pause(2000); continue; }
      const lignes = (t.journal || '').trim().split('\n');
      el('#lvEtat').textContent = lignes[lignes.length - 1] || 'Démarrage…';
      if (live.en_cours && live.reseau) {
        const part = live.n_modeles > 1 ? `Modèle ${live.i}/${live.n_modeles} · ` : '';
        el('#lvTitre').innerHTML = `<span class="spin"></span>${part}${esc(live.modele)} — passage ${live.epoch}/${live.epochs}`;
        el('#lvBarre').style.width = (100 * live.epoch / live.epochs) + '%';
        const cle = live.epoch + ':' + live.modele;
        if (cle !== dernier) {
          dernier = cle;
          el('#lvReseau').innerHTML = reseau({ ...live.reseau, noms: live.noms, classes: live.classes, couches: live.couches, n_entrees: live.n_entrees, n_classes: live.sorties }, 0);
          el('#lvCourbes').innerHTML = courbes(live.courbes, 'données non vues');
        }
      }
      if (t.etat !== 'en cours') {
        if (mon !== suiviActif) return;
        zone.hidden = t.etat === 'terminée';
        if (t.etat !== 'terminée') {
          const erreur = lignes.reverse().find(l => l.startsWith('ERREUR :'));
          zone.innerHTML = `<div class="alert"><b>${t.etat === 'arrêtée' ? 'Entraînement arrêté.' : 'L\'entraînement a échoué.'}</b> ${esc(erreur ? erreur.slice(9) : t.etat === 'arrêtée' ? '' : t.conseil || '')}</div>`;
        }
        fin(t);
        return;
      }
      await pause(1000);
    }
  }

  async function entrainer(zone, corps, fin) {
    const fiche = await post('/api/entrainer', corps);
    return suivre(zone, fiche, fin);
  }

  /* Au chargement d'une page : reprend le suivi d'un entraînement déjà lancé */
  async function reprendre(zone, fin) {
    const l = await api('/api/taches');
    const f = l.find(x => x.etat === 'en cours' && x.libelle.startsWith('Entraînement'));
    if (!f) return false;
    suivre(zone, f, fin);
    return true;
  }

  /* Les trois façons de régler un modèle, identiques sur toutes les pages de modèles : réglages
     par défaut, recherche automatique (Optuna) ou valeurs choisies à la main. `o.optuna` : null si
     Optuna est disponible, sinon la raison pour laquelle la pastille est grisée. `o.sansOptuna` :
     méthode où Optuna n'apporte rien (la méthode choisit déjà seule) : pastille absente. */
  function modeReglage(zone, o) {
    zone.innerHTML = '<button data-m="defaut">Par défaut</button>' + (o.sansOptuna ? '' : '<button data-m="optuna">Automatique (Optuna)</button>') + '<button data-m="manuel">Manuel</button>';
    const maj = m => zone.querySelectorAll('button').forEach(b => {
      b.classList.toggle('on', b.dataset.m === m);
      b.disabled = b.dataset.m === 'optuna' && !!o.optuna;
      b.title = b.dataset.m === 'optuna' && o.optuna ? o.optuna : '';
    });
    zone.onclick = e => { const b = e.target.closest('button[data-m]'); if (b && !b.disabled) { maj(b.dataset.m); o.change(b.dataset.m); } };
    return maj;
  }
  window.VIZ = { resultat, entrainer, reprendre, decoupage, pc, ACT, modeReglage };
})();
