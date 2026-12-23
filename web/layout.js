/* Cadre commun : menu, en-tête, mode simple, petits outils.
   100 % local : aucune ressource n'est chargée depuis internet. */
(function () {
  const get = (k, d) => { try { return localStorage.getItem(k) || d; } catch (e) { return d; } };
  const set = (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} };

  /* thème : « clair », « sombre » ou « auto » (celui de l'ordinateur) */
  const sombreAuto = () => window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches;
  const appliqueTheme = () => {
    const t = get('dst.theme', 'clair');
    document.documentElement.dataset.theme = t === 'sombre' || (t === 'auto' && sombreAuto()) ? 'dark' : 'light';
  };
  appliqueTheme();
  window.addEventListener('storage', appliqueTheme);

  const simple = get('dst.simple', '1') !== '0';
  document.body.classList.toggle('simple', simple);
  const icone = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="8" fill="#282828"/>'
    + '<rect x="20" y="6" width="5" height="5" fill="#e9872c"/><rect x="12" y="6" width="5" height="5" fill="#e9872c"/>'
    + '<rect x="20" y="14" width="5" height="5" fill="#e9872c"/></svg>';
  document.head.insertAdjacentHTML('beforeend', `<link rel="icon" href="data:image/svg+xml,${encodeURIComponent(icone)}">`);

  /* Carte du produit : le chemin de la vie de la donnée (CONTEXTE_PROJET.md §12.1).
     v = version prévue ; un élément sans href n'est pas encore construit (affiché grisé). */
  const CARTE = [
    { id: 'donnees', nom: 'Données', desc: 'Faire entrer les données et vérifier qu\'elles sont saines.', items: [
      { id: 'import', nom: 'Import', v: 'V1', href: 'importer.html', rubrique: 'Entrée et contrôle' },
      { id: 'verification', nom: 'Vérification et nettoyage', v: 'V1', href: 'verification.html', rubrique: 'Entrée et contrôle' },
      { id: 'decoupage', nom: 'Découpage', v: 'V1', href: 'decoupage.html', rubrique: 'Préparation' },
      { nom: 'Génération', v: 'V3', rubrique: 'Préparation' }] },
    { id: 'analyse', nom: 'Analyse', desc: 'Comprendre les données, les modéliser, les comparer.', items: [
      { id: 'univarie', nom: 'Univariée', href: 'univarie.html', rubrique: 'Analyse descriptive' },
      { id: 'bivarie', nom: 'Bivariée', href: 'bivarie.html', rubrique: 'Analyse descriptive', plus: ['multiples'] },
      { nom: 'Multivariée', v: 'V1', defaut: 'corr', rubrique: 'Analyse descriptive', sous: [
        { id: 'acp', nom: 'ACP', href: 'multivarie.html?m=acp' },
        { id: 'afcm', nom: 'AFCM', href: 'multivarie.html?m=afcm' },
        { id: 'tsne', nom: 't-SNE', href: 'tsne.html' },
        { id: 'corr', nom: 'Corrélations', href: 'correlations.html' }] },
      { id: 'serie', nom: 'Série temporelle', href: 'serie.html', rubrique: 'Analyses spécialisées' },
      { id: 'carte', nom: 'Carte', href: 'carte.html', rubrique: 'Analyses spécialisées' },
      { id: 'texte', nom: 'Analyse de texte', href: 'texte.html', rubrique: 'Analyses spécialisées' },
      { nom: 'Régression', v: 'V1', defaut: 'lineaire', rubrique: 'Modèles', sous: [
        { id: 'lineaire', nom: 'Régression linéaire', href: 'regression.html?kind=lineaire' },
        { id: 'ridge', nom: 'Ridge', href: 'regression.html?kind=ridge' },
        { id: 'lasso', nom: 'Lasso', href: 'regression.html?kind=lasso' },
        { id: 'mlpreg', nom: 'MLP', href: 'regression.html?kind=mlp' }] },
      { nom: 'Classification supervisée', v: 'V1', defaut: 'logreg', rubrique: 'Modèles', sous: [
        { id: 'logreg', nom: 'Régression logistique', href: 'modele.html?kind=logreg' },
        { id: 'mlp', nom: 'MLP', href: 'modele.html?kind=mlp' },
        { id: 'cart', nom: 'CART', href: 'modele.html?kind=cart' },
        { id: 'rf', nom: 'Forêt aléatoire', href: 'modele.html?kind=rf' },
        { id: 'boost', nom: 'Boosting', href: 'modele.html?kind=boost' },
        { id: 'nb', nom: 'Naive Bayes', href: 'modele.html?kind=nb' },
        { id: 'knn', nom: 'KNN', href: 'modele.html?kind=knn' },
        { id: 'svm', nom: 'SVM', href: 'modele.html?kind=svm' }] },
      { nom: 'Classification non supervisée (clustering)', v: 'V1', defaut: 'kmeans', rubrique: 'Modèles', sous: [
        { id: 'kmeans', nom: 'K-means', href: 'clustering.html' },
        { id: 'cah', nom: 'CAH', href: 'cah.html' }] },
      { id: 'archi', nom: 'Architectures', href: 'architectures.html', fin: true, rubrique: 'Modèles' }] },
    { id: 'exploitation', nom: 'Exploitation', desc: 'Retrouver, réutiliser et montrer son travail.', items: [
      { id: 'coder', nom: 'Code R', href: 'exploitation.html', rubrique: 'Code' },
      { nom: 'Code Python', v: 'V2 ou V3', rubrique: 'Code' },
      { nom: 'Visualisation', v: 'V2', rubrique: 'Restitution' }] }
  ];
  const key = document.body.dataset.page;
  const tag = v => `<i class="tag" title="${/^V\d/.test(v) ? 'Version prévue' : 'En attente de validation de l\'utilisateur'}">${v}</i>`;
  const off = (nom, v, cls) => `<div class="it off adv ${cls || ''}" title="Pas encore disponible"><span>${nom}</span>${v ? tag(v) : ''}</div>`;
  const lien = (it, cls) => `<a class="it ${cls || ''} ${it.id === key ? 'on' : ''}" data-id="${it.id}" href="${it.href}"><span>${it.nom}</span></a>`;
  const entree = it => {
    if (it.href) return lien(it, it.fin ? 'fin' : '') + (it.sous || []).map(s => lien(s, 's2')).join('');
    if (!it.sous) return off(it.nom, it.v);
    const ouvert = it.sous.some(s => s.id === key) ? ' open' : '';
    const dispo = it.sous.some(s => s.href);
    return `<details class="sub"${ouvert}><summary class="it ${dispo ? '' : 'off'}" title="${dispo ? 'Certaines méthodes ne sont pas encore disponibles' : 'Pas encore disponible'}"><span>${it.nom}</span>${dispo ? '' : tag(it.v)}</summary>`
      + it.sous.map(s => s.href ? lien(s, 's2') : off(s, it.v, 's2')).join('') + '</details>';
  };
  const groupes = CARTE.map(g => `<details class="grp" data-bloc="${g.id}"${g.items.some(i => i.id === key || (i.sous || []).some(x => x.id === key)) || !CARTE.some(x => x.items.some(i => i.id === key || (i.sous || []).some(y => y.id === key))) && g === CARTE[0] ? ' open' : ''}><summary>${g.nom}</summary>${g.items.map((it, k) => (it.rubrique && (k === 0 || g.items[k - 1].rubrique !== it.rubrique) ? `<div class="rub ${g.items.some(x => x.rubrique === it.rubrique && (x.href || x.sous)) ? '' : 'adv'}">${it.rubrique}</div>` : '') + entree(it)).join('')}</details>`).join('');
  document.body.insertAdjacentHTML('afterbegin',
    `<aside class="side">
      <div class="brand"><span class="logo">D</span><div><b>DST</b><small>Data Science Toolbox</small></div></div>
      <a class="projetCourant" href="index.html#projets" title="Changer de projet"><small>Projet</small><b id="projetNom">…</b></a>
      <nav class="nav"><a href="index.html" class="${key === 'home' ? 'on' : ''}"><span class="n">⌂</span>Accueil</a>
        <a href="comprendre.html" class="${key === 'comprendre' ? 'on' : ''}"><span class="n">?</span>Comprendre DST</a>
        <a href="parametres.html" class="${key === 'parametres' ? 'on' : ''}"><span class="n">⚙</span>Paramètres</a></nav>
      <div class="cherche"><input class="in" id="cherche" type="search" placeholder="Chercher une page…" aria-label="Chercher une page"></div>
      <div class="carte" id="carte">${groupes}<p class="muted small" id="rienTrouve" hidden style="padding:8px 12px">Aucune page ne correspond.</p></div>
      <div class="sidefoot">
        <div class="muted" style="font-size:12px;margin-bottom:8px">Tout reste sur ton ordinateur.</div>
        <button class="btn sm" id="quitBtn">Quitter DST</button>
        <a class="small muted" href="contributeurs.html" style="display:block;margin-top:10px">Contributeurs</a>
        <a class="small muted" href="https://github.com/AverageVCOD/Data-Scientist-Toolbox" target="_blank" rel="noopener" style="display:block;margin-top:4px">DST sur GitHub</a>
      </div>
    </aside>`);

  /* la page développeur n'existe que chez le développeur : le lien n'apparaît que si le serveur la trouve */
  fetch('/api/dev/present').then(r => r.json()).then(d => {
    if (d.present) document.querySelector('.nav').insertAdjacentHTML('beforeend',
      `<a href="dev.html" class="${key === 'dev' ? 'on' : ''}"><span class="n">&lt;/&gt;</span>Développeur</a>`);
  }).catch(() => {});

  const actif = document.querySelector('.carte a.on');
  if (actif) actif.scrollIntoView({ block: 'nearest' });

  fetch('/api/projets').then(r => r.json()).then(d => {
    const a = d.projets.find(p => p.actif);
    document.getElementById('projetNom').textContent = a ? a.nom : '—';
  }).catch(() => {});

  const main = document.querySelector('main');
  main.classList.add('main'); main.id = 'contenu'; main.tabIndex = -1;
  document.body.insertAdjacentHTML('afterbegin', '<a class="skip" href="#contenu">Aller au contenu</a>');
  main.insertAdjacentHTML('afterbegin',
    `<header class="top">
      <div><h1>${document.body.dataset.title}</h1><p>${document.body.dataset.sub}</p></div>
      <div class="top-r">
        <button type="button" class="btn sm menuBtn" id="menuBtn" aria-label="Ouvrir le menu">☰ Menu</button>
        <button type="button" class="theme" id="tailleBtn" aria-label="Changer la taille du texte" title="Taille du texte">Aa</button>
        <button type="button" class="theme" id="themeBtn" aria-label="Passer en mode nuit" title="Mode nuit / mode clair">☾</button>
        <label class="switch"><input type="checkbox" id="simpleSw" ${simple ? 'checked' : ''}><span></span><b id="simpleLib">${simple ? 'Mode simple' : 'Mode avancé'}</b></label>
      </div>
    </header>`);

  /* Annuler / Rétablir : sur les pages qui modifient les données */
  if (['import', 'verification'].includes(document.body.dataset.page)) {
    main.querySelector('.top-r').insertAdjacentHTML('afterbegin',
      `<span class="histo"><button type="button" class="btn sm" id="annulerBtn" disabled>↶ Annuler</button>
       <button type="button" class="btn sm" id="retablirBtn" disabled>↷ Rétablir</button></span>`);
    const boutons = [['annuler', 'annulerBtn', 'Annuler'], ['retablir', 'retablirBtn', 'Rétablir']];
    const majHisto = () => fetch('/api/historique').then(r => r.json()).then(h => {
      boutons.forEach(([sens, id, verbe]) => {
        const b = document.getElementById(id);
        b.disabled = !h[sens];
        b.title = h[sens] ? `${verbe} : ${h[sens]}` : `Rien à ${verbe.toLowerCase()}`;
        b.setAttribute('aria-label', b.title);
      });
    }).catch(() => {});
    boutons.forEach(([sens, id]) => {
      document.getElementById(id).onclick = ev => {
        ev.target.disabled = true;
        fetch('/api/historique/' + sens, { method: 'POST' }).then(() => location.reload());
      };
    });
    window.addEventListener('dst-change', majHisto);
    majHisto();
  }

  /* Taille du texte : 4 niveaux, gardés d'une page à l'autre (le zoom du navigateur marche aussi) */
  const TAILLES = [0.9, 1, 1.15, 1.3];
  const appliqueTaille = () => { main.style.zoom = TAILLES[Math.min(3, Math.max(0, +get('dst.taille', '1')))]; };
  appliqueTaille();
  document.getElementById('tailleBtn').onclick = () => {
    set('dst.taille', String((+get('dst.taille', '1') + 1) % TAILLES.length)); appliqueTaille();
    document.getElementById('tailleBtn').title = `Taille du texte : ${Math.round(100 * TAILLES[+get('dst.taille', '1')])} %`;
  };

  /* Petit écran : le menu de gauche est caché ; ce bouton l'ouvre par-dessus la page. */
  const side = document.querySelector('.side');
  document.getElementById('menuBtn').onclick = () => side.classList.toggle('ouvert');
  document.addEventListener('click', e => {
    if (side.classList.contains('ouvert') && !side.contains(e.target) && e.target.id !== 'menuBtn') side.classList.remove('ouvert');
  });

  const majBoutonTheme = () => {
    const nuit = document.documentElement.dataset.theme === 'dark', b = document.getElementById('themeBtn');
    b.textContent = nuit ? '☀' : '☾'; b.setAttribute('aria-label', nuit ? 'Passer en mode clair' : 'Passer en mode nuit');
  };
  majBoutonTheme();
  document.getElementById('themeBtn').onclick = () => {
    set('dst.theme', document.documentElement.dataset.theme === 'dark' ? 'clair' : 'sombre');
    appliqueTheme(); majBoutonTheme();
  };
  /* Explications secondaires : les blocs details.plus sont repliés en mode simple, ouverts en mode avancé */
  const initPlus = racine => (racine.querySelectorAll ? racine.querySelectorAll('details.plus:not([data-init])') : []).forEach(d => {
    d.dataset.init = '1'; d.open = !document.body.classList.contains('simple');
  });
  /* Longs tableaux à lire (plus de 15 lignes, sans champ ni bouton à utiliser) : repliés en mode simple pour ne pas effrayer, ouverts en mode avancé.
     Un tableau rouvert par l'utilisateur le reste quand la page le redessine (tri, filtre). */
  const ouverts = new Set();
  const cleTable = t => { const h = t.closest('[id]'); return (h ? h.id : '') + '#' + [...(h || document.body).querySelectorAll('table')].indexOf(t); };
  const replierTables = racine => (racine.querySelectorAll ? racine.querySelectorAll('main table:not([data-fixe])') : []).forEach(t => {
    if (t.closest('details') || t.rows.length <= 15 || t.querySelector('input, select, textarea, button')) return;
    const d = document.createElement('details'); d.className = 'plus tablong';
    const cle = cleTable(t), n = t.rows.length - 1;
    d.innerHTML = `<summary>Afficher le tableau (${n} lignes)</summary>`;
    t.replaceWith(d); d.appendChild(t);
    d.dataset.init = '1'; d.open = !document.body.classList.contains('simple') || ouverts.has(cle);
    d.firstChild.addEventListener('click', () => setTimeout(() => { if (d.open) ouverts.add(cle); else ouverts.delete(cle); }));
  });
  initPlus(document); replierTables(document);
  new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(n => {
    if (n.nodeType !== 1) return;
    if (n.matches('details.plus')) initPlus(n.parentNode); else initPlus(n);
    replierTables(n.matches('table') ? n.parentNode : n);
  }))).observe(document.body, { childList: true, subtree: true });
  document.getElementById('simpleSw').onchange = e => {
    document.querySelectorAll('details.plus').forEach(d => { d.open = !e.target.checked; });
    document.body.classList.toggle('simple', e.target.checked);
    set('dst.simple', e.target.checked ? '1' : '0');
    document.getElementById('simpleLib').textContent = e.target.checked ? 'Mode simple' : 'Mode avancé';
  };

  /* Recherche dans le menu : masque ce qui ne correspond pas et ouvre les groupes concernés */
  document.getElementById('cherche').oninput = e => {
    const q = e.target.value.trim().toLowerCase();
    const carte = document.getElementById('carte');
    let trouve = 0;
    carte.querySelectorAll('.ctx').forEach(c => c.remove());
    carte.querySelectorAll('.it').forEach(a => {
      const ok = !q || a.textContent.toLowerCase().includes(q);
      a.hidden = !ok; if (ok) trouve++;
      /* pendant la recherche, on précise de quelle famille vient un résultat (deux « MLP » par exemple) */
      const famille = a.closest('details.sub');
      if (q && ok && famille && famille.querySelector('summary') !== a) {
        const nom = famille.querySelector('summary span');
        if (nom) a.insertAdjacentHTML('beforeend', `<small class="ctx">${nom.textContent.replace(/\s*\(\d+\)$/, '')}</small>`);
      }
    });
    carte.querySelectorAll('details').forEach(d => {
      const visibles = [...d.querySelectorAll('.it')].some(a => !a.hidden);
      d.hidden = !visibles;
      if (q && visibles) d.open = true;
    });
    carte.querySelectorAll('.rub').forEach(r => {
      let e = r.nextElementSibling, vu = false;
      while (e && !e.classList.contains('rub')) {
        vu = vu || (!e.hidden && (e.matches('.it') || !!e.querySelector('.it:not([hidden])')));
        e = e.nextElementSibling;
      }
      r.hidden = !vu;
    });
    document.getElementById('rienTrouve').hidden = !q || trouve > 0;
  };

  /* Écran peu haut (moins de 800 px) : un seul bloc du menu ouvert à la fois, pour que les trois
     titres (Données, Analyse, Exploitation) restent visibles sans faire défiler */
  document.querySelectorAll('.carte details.grp').forEach(d => d.addEventListener('toggle', () => {
    if (d.open && window.innerHeight < 800) document.querySelectorAll('.carte details.grp').forEach(o => { if (o !== d) o.open = false; });
  }));

  /* Paragraphes d'explication longs : une phrase par ligne, pour rester lisibles. */
  const aerer = racine => racine.querySelectorAll('main p:not([data-aere])').forEach(p => {
    p.dataset.aere = '1';
    if (p.textContent.length < 170 || p.innerHTML.includes('<br')) return;
    p.innerHTML = p.innerHTML.replace(/([.!?])\s+(?=[A-ZÉÈÊÀÂÎÔÛ«])/g, '$1<br>');
  });
  /* Longues listes de variables (12 cases ou plus) : un champ pour filtrer par le nom. */
  const filtrer = liste => {
    const champ = liste.parentElement.querySelector(':scope > input.filtre');
    const q = champ ? (champ.value || '').trim().toLowerCase() : '';
    const voir = liste.dataset.voirOff === '1';
    liste.querySelectorAll(':scope > label').forEach(l => {
      l.hidden = (!voir && l.classList.contains('off')) || (!!q && !l.textContent.toLowerCase().includes(q));
    });
  };
  /* Les variables que l'analyse ne peut pas utiliser sont masquées ; une case les fait réapparaître. */
  const filtres = () => document.querySelectorAll('main #vars, main #varsReg, main .var').forEach(liste => {
    const nbOff = liste.querySelectorAll(':scope > label.off').length;
    const parent = liste.parentElement;
    if (liste.querySelectorAll(':scope > label').length >= 12 && !parent.querySelector(':scope > input.filtre')) {
      liste.insertAdjacentHTML('beforebegin', '<input class="in filtre" type="search" placeholder="Filtrer les variables…" aria-label="Filtrer les variables">');
      liste.previousElementSibling.oninput = () => filtrer(liste);
    }
    let bascule = parent.querySelector(':scope > label.voir-off');
    if (nbOff && !bascule) {
      liste.insertAdjacentHTML('beforebegin', '<label class="small muted voir-off" style="display:block;margin:6px 0"><input type="checkbox"> <span></span></label>');
      bascule = liste.previousElementSibling;
      bascule.querySelector('input').onchange = e => { liste.dataset.voirOff = e.target.checked ? '1' : '0'; filtrer(liste); };
    }
    if (bascule) {
      if (bascule.hidden === !!nbOff) bascule.hidden = !nbOff;
      const t = `Afficher les variables indisponibles (${nbOff})`, sp = bascule.querySelector('span');
      if (sp.textContent !== t) sp.textContent = t;
    }
    filtrer(liste);
  });
  new MutationObserver(() => { aerer(document); filtres(); }).observe(document.querySelector('main'), { childList: true, subtree: true });
  aerer(document);

  /* Lexique : chaque mot du lexique rencontré dans un texte explicatif (jamais dans un titre, un
     bouton ou un tableau) devient un lien discret vers sa définition, une fois par paragraphe. */
  const lexique = fetch('lexique.json').then(r => r.json()).catch(() => ({ termes: [] }));
  let motif = null; const parTerme = new Map();
  const PROSE = 'p, li, .tip, .hint, .alert', EXCLUS = 'a, button, label, select, textarea, code, pre, svg, h1, h2, h3, h4, summary, td, th, .qm, .pill, .tag';
  function lierElement(el) {
    const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    const noeuds = []; while (w.nextNode()) noeuds.push(w.currentNode);
    const deja = new Set();
    noeuds.forEach(n => {
      if (!n.parentElement || n.parentElement.closest(EXCLUS) || !/\S/.test(n.nodeValue)) return;
      const txt = n.nodeValue, frag = document.createDocumentFragment(); let fin = 0, trouve = false;
      motif.lastIndex = 0;
      for (let m; (m = motif.exec(txt));) {
        const t = parTerme.get(m[1].toLowerCase());
        if (!t || deja.has(t.id)) continue;
        deja.add(t.id); trouve = true;
        const a = document.createElement('a');
        a.className = 'lex'; a.href = 'comprendre.html#lex-' + t.id; a.title = t.def; a.textContent = m[0];
        frag.append(txt.slice(fin, m.index), a); fin = m.index + m[0].length;
      }
      if (trouve) { frag.append(txt.slice(fin)); n.replaceWith(frag); }
    });
  }
  const lier = () => {
    if (!motif) return;
    document.querySelectorAll(PROSE.split(', ').map(x => `main ${x}:not([data-lex])`).join(', ')).forEach(el => {
      el.dataset.lex = '1';
      if (!el.closest('#p-mots')) lierElement(el);
    });
  };
  lexique.then(l => {
    if (!l.termes.length) return;
    l.termes.forEach(t => parTerme.set(t.terme.toLowerCase(), t));
    const noms = l.termes.map(t => t.terme).sort((a, b) => b.length - a.length).map(t => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
    motif = new RegExp(`(?<![\\p{L}\\p{N}-])(${noms.join('|')})(?:s|x)?(?![\\p{L}\\p{N}-])`, 'giu');
    lier();
  });
  let minuterie = null;
  new MutationObserver(() => { clearTimeout(minuterie); minuterie = setTimeout(lier, 150); }).observe(document.querySelector('main'), { childList: true, subtree: true });

  /* Aide : un « ? » grisé à côté d'une notion (attribut data-aide="clé") ouvre une fenêtre
     dont le contenu vient de cours.json (vide pour l'instant : le cours arrivera plus tard). */
  const decorerAides = racine => (racine || document).querySelectorAll('[data-aide]:not([data-aide-ok])').forEach(el => {
    el.dataset.aideOk = '1';
    el.insertAdjacentHTML('beforeend', `<button type="button" class="qm" data-cle="${el.dataset.aide}" title="Aide sur cette notion" aria-label="Aide sur cette notion">?</button>`);
  });
  document.addEventListener('click', async e => {
    const b = e.target.closest('.qm, .qm-svg');
    if (!b) return;
    e.preventDefault(); e.stopPropagation();
    let cours = {};
    try { cours = await (await fetch('cours.json', { cache: 'no-cache' })).json(); } catch (x) { cours = {}; }
    const mot = (await lexique).termes.find(t => t.id === b.dataset.cle);
    const cle = b.dataset.cle, cr = cours[cle];
    const titre = (mot ? mot.terme : (cr && cr.titre) || cle).replace(/[<>&]/g, '');
    const defin = mot ? `<p>${esc(mot.def)}</p>${cr ? '' : `<p class="small"><a href="comprendre.html#lex-${mot.id}">Voir dans le lexique</a></p>`}` : '';
    const detail = cr ? (cr.auteur ? `<p class="small muted" style="margin:10px 0 4px">Cours de ${esc(cr.auteur)}.</p>` : '<div class="cours-temp">TEMPORAIRE - GÉNÉRÉ PAR CLAUDE</div>') + `<div class="cours">${cr.html}</div>` : (mot ? '' : '<p class="muted">Le cours sur cette notion sera ajouté ici prochainement.</p>');
    let d = document.getElementById('aideDlg');
    if (!d) { d = document.createElement('dialog'); d.id = 'aideDlg'; d.className = 'aide'; document.body.appendChild(d); }
    d.innerHTML = (cr ? (cr.auteur ? `<span class="claude-tag prof">${esc(cr.auteur)}</span>` : '<span class="claude-tag">Claude</span>') : '') + `<h2>${titre}</h2>` + defin + detail
      + '<form method="dialog" style="margin-top:16px;text-align:right"><button class="btn sm">Fermer</button></form>';
    d.showModal();
  });
  decorerAides();
  new MutationObserver(() => decorerAides()).observe(document.body, { childList: true, subtree: true });

  /* Bilan de santé : un point orange à côté des pages qui ont quelque chose à régler */
  /* Le bilan est relu après chaque modification : le menu suit toujours l'état réel du projet. */
  const lireSante = () => fetch('/api/sante').then(r => r.json()).catch(() => null);
  let sante = lireSante();
  function appliquerSante(b) {
    document.querySelectorAll('.carte [data-id]').forEach(a => {
      a.hidden = false; a.classList.remove('warn');
      if (a.dataset.t0 === undefined) a.dataset.t0 = a.title || '';
      a.title = a.dataset.t0;
    });
    document.querySelectorAll('.carte summary.warn').forEach(x => x.classList.remove('warn'));
    if (!b) return;
    /* pages inutilisables avec ce jeu de données : retirées du menu (sauf celle qu'on regarde) */
    (b.indisponibles || []).forEach(p => {
      const a = document.querySelector(`.carte [data-id="${p.id}"]`);
      if (a && !a.classList.contains('on')) a.hidden = true;
    });
    document.querySelectorAll('.carte details.sub').forEach(d => {
      const liens = [...d.querySelectorAll('[data-id]')];
      d.hidden = liens.length > 0 && liens.every(x => x.hidden);
    });
    (b.points || []).forEach(p => {
      const a = document.querySelector(`.carte [data-id="${p.id}"]`);
      if (!a) return;
      a.classList.add('warn'); a.title = (a.title ? a.title + '\n' : '') + p.texte;
      const sub = a.closest('details.sub'); if (sub) sub.querySelector('summary').classList.add('warn');
    });
  }
  sante.then(appliquerSante);
  let rafraichi = null;
  window.addEventListener('dst-change', () => {
    clearTimeout(rafraichi);
    rafraichi = setTimeout(() => { sante = lireSante(); window.DST.sante = sante; sante.then(appliquerSante); window.dispatchEvent(new CustomEvent('dst-sante')); }, 350);
  });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) window.dispatchEvent(new Event('dst-change')); });

  /* Petits outils partagés */
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const fr = (n, d = 0) => Number(n).toLocaleString('fr-FR', { minimumFractionDigits: d, maximumFractionDigits: d });

  /* Fenêtre de confirmation (pop-up) : renvoie true si l'utilisateur confirme */
  function confirmer(titre, html, oui = 'Oui, continuer') {
    return new Promise(fin => {
      const d = document.createElement('dialog'); d.className = 'popup'; d.setAttribute('aria-labelledby', 'popupTitre');
      d.innerHTML = `<h3 id="popupTitre" style="margin:0 0 8px">${esc(titre)}</h3><div class="small">${html}</div>
        <div class="row" style="margin-top:14px;justify-content:flex-end"><button class="btn" data-r="0">Annuler</button><button class="btn primary" data-r="1">${esc(oui)}</button></div>`;
      d.addEventListener('close', () => { fin(d.returnValue === '1'); d.remove(); });
      d.addEventListener('click', e => { const b = e.target.closest('[data-r]'); if (b) d.close(b.dataset.r); });
      document.body.appendChild(d); d.showModal(); d.querySelector('[data-r="0"]').focus();
    });
  }

  /* Appel du serveur local ; en cas d'erreur, un message en français, jamais « Erreur 500 » seul */
  /* Calculs qui peuvent durer : un bandeau les signale, grise l'ancien résultat et permet de les
     arrêter. Pour ceux de `REMPLACES`, une nouvelle demande abandonne la précédente. */
  const REMPLACES = /^\/api\/(bivarie(\?a=|$)|univarie\/variable|serie$|carte$|tableau$|multivarie\/(correlations|acp|tsne|afcm)$|texte\/mots$)/;
  const LONGS = /^\/api\/(bivarie\?|univarie\/|serie$|carte$|tableau$|multivarie\/(correlations|acp|tsne|afcm)$|multiples$|fuites$|texte\/(analyse|mots)$|regression\/[^/]+$|clustering\/[^/]+(\/comparer)?$)/;
  const demandes = new Map();      // numéro -> { debut, arret, chemin }
  let horloge = null;
  function suivreCalculs() {
    const lents = [...demandes].filter(([, d]) => Date.now() - d.debut > 700);
    let b = document.getElementById('calculBandeau');
    document.querySelectorAll('#resultat, #mtResultat, #detail, #zoneComp')
      .forEach(z => z.classList.toggle('perime', lents.length > 0));
    if (!demandes.size) { clearInterval(horloge); horloge = null; }
    if (!lents.length) { if (b) b.remove(); return; }
    if (!b) {
      b = document.createElement('div'); b.id = 'calculBandeau'; b.setAttribute('role', 'status');
      b.innerHTML = '<span class="spin"></span><span></span> <button type="button" class="btn sm">Arrêter ce calcul</button>';
      b.querySelector('button').onclick = () => demandes.forEach((d, n) => {
        fetch('/api/calcul/' + n + '/arreter', { method: 'POST' }).catch(() => {});
        d.arret.abort('arret');
      });
      document.body.appendChild(b);
    }
    const s = Math.round((Date.now() - Math.min(...lents.map(([, d]) => d.debut))) / 1000);
    b.children[1].textContent = `Calcul en cours… ${s} s`;
  }

  async function api(path, options) {
    const poste = options && options.method === 'POST';
    const long = LONGS.test(path) && (poste || !/^\/api\/(regression|clustering)\//.test(path));
    let numero = null, arret = null;
    if (long) {
      const chemin = path.split('?')[0];
      if (REMPLACES.test(path)) demandes.forEach(d => { if (d.chemin === chemin) d.arret.abort('remplace'); });
      numero = Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
      arret = new AbortController();
      demandes.set(numero, { debut: Date.now(), arret, chemin });
      horloge = horloge || setInterval(suivreCalculs, 250);
      options = { ...options, signal: arret.signal, headers: { ...((options || {}).headers || {}), 'X-Calcul': numero } };
    }
    let rep, data = null;
    try {
      try {
        rep = await fetch(path, options);
        try { data = await rep.json(); } catch (e) { if (arret && arret.signal.aborted) throw e; }
      } catch (e) {
        /* demande dépassée : on ne rend rien, la suivante affichera son résultat */
        if (arret && arret.signal.reason === 'remplace') {
          demandes.delete(numero); suivreCalculs();
          return await new Promise(() => {});
        }
        if (arret && arret.signal.reason === 'arret') {
          throw new Error('Calcul arrêté. DST termine au plus l\'étape en cours, sans rien enregistrer.');
        }
        throw new Error('DST ne répond plus. Il a peut-être été fermé : relance lancer.bat.');
      }
    } finally {
      if (long) { demandes.delete(numero); suivreCalculs(); }
    }
    if (rep.status === 423 && data && data.gigo) {
      bandeauGigo(data.detail);
      throw new Error(data.detail);
    }
    if (!rep.ok) throw new Error((data && data.detail) || `Le serveur a répondu une erreur (${rep.status}).`);
    if (options && options.method && options.method !== 'GET') window.dispatchEvent(new Event('dst-change'));
    return data;
  }

  /* La jauge unique « prêt à analyser », sur l'Accueil, l'Import et la Vérification */
  if (['home', 'import', 'verification'].includes(document.body.dataset.page)) {
    const dessinerPret = () => fetch('/api/preparation').then(r => r.json()).then(p => {
      document.getElementById('pretBandeau')?.remove();
      if (p.vide) return;
      const liste = l => l.map(x => `<a href="${x.href}">${esc(x.texte)}</a> <span class="muted">(${esc(x.page)})</span>`).join(' · ');
      const b = document.createElement('div'); b.id = 'pretBandeau';
      b.className = p.pret ? 'tip bonbox' : 'alert'; b.setAttribute('role', 'status');
      const effet = !p.gigo ? ' Le mode GIGO est désactivé : les analyses restent possibles, mais leurs résultats seront moins fiables.'
        : p.bloquants.every(x => x.code === 'doublons') ? ' Tant que ce point n\'est pas réglé, toutes les analyses sont bloquées, sauf l\'Analyse de texte.'
        : ' Tant que ces points ne sont pas réglés, <b>toutes les analyses sont bloquées</b> (mode GIGO).';
      b.innerHTML = (p.pret ? '<b>✓ Prêt à analyser.</b> Aucun point bloquant.' : `<b>Pas encore prêt à analyser</b> : ${liste(p.bloquants)}.${effet}`)
        + (p.conseils.length ? `<div class="small" style="margin-top:6px">À regarder, sans bloquer : ${liste(p.conseils)}.</div>` : '');
      document.querySelector('main > header.top').insertAdjacentElement('afterend', b);
    }).catch(() => {});
    dessinerPret();
    window.addEventListener('dst-sante', dessinerPret);
  }

  /* Pages du réseau de neurones : prévenir tout de suite si PyTorch manque */
  if (['mlp', 'mlpreg'].includes(document.body.dataset.page)) {
    fetch('/api/env').then(r => r.json()).then(e => {
      const t = (e.outils || []).find(o => o.id === 'torch');
      if (!t || t.installe) return;
      const b = document.createElement('div'); b.className = 'alert'; b.setAttribute('role', 'alert');
      b.innerHTML = 'PyTorch n\'est pas installé : le réseau de neurones ne pourra pas s\'entraîner. Installe-le depuis l\'<a href="index.html#ordi:torch">Accueil, onglet « Mon ordinateur »</a>.';
      document.querySelector('main > header.top').insertAdjacentElement('afterend', b);
    }).catch(() => {});
  }

  /* Mode GIGO : le message du serveur, avec des liens vers l'Accueil et vers l'interrupteur */
  /* le dernier bouton cliqué : c'est sous lui que le refus du mode GIGO s'affiche */
  let dernierBouton = null;
  document.addEventListener('click', e => { dernierBouton = e.target.closest ? e.target.closest('button') : null; }, true);

  function bandeauGigo(texte) {
    const lier = t => esc(t).replace('page Import', '<a href="importer.html">page Import</a>')
      .replace('Vérification et nettoyage', '<a href="verification.html">Vérification et nettoyage</a>')
      .replace('paramètres', '<a href="parametres.html#gigo">paramètres</a>');
    let b = document.getElementById('gigoBandeau');
    if (!b) {
      b = document.createElement('div'); b.id = 'gigoBandeau'; b.className = 'alert'; b.setAttribute('role', 'alert');
      document.querySelector('main > header.top').insertAdjacentElement('afterend', b);
    }
    b.innerHTML = lier(texte);
    /* le même message juste sous le bouton cliqué, visible sans remonter la page */
    document.getElementById('gigoPres')?.remove();
    const bouton = dernierBouton;
    const place = b.getBoundingClientRect();           // déjà à l'écran : on ne le répète pas
    if (bouton && bouton.isConnected && (place.bottom < 0 || place.top > window.innerHeight)) {
      const p = document.createElement('div'); p.id = 'gigoPres'; p.className = 'alert small'; p.setAttribute('role', 'alert');
      p.style.marginTop = '8px'; p.innerHTML = lier(texte);
      bouton.insertAdjacentElement('afterend', p);
      p.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    }
  }

  /* Réglages de l'utilisateur, lus une fois ; types affichés avec leur nom technique s'il le veut */
  const TYPES_TECH = { 'coordonnée': 'réel (float)', 'quantitative continue': 'réel (float)', 'quantitative discrète': 'entier (int)',
    'qualitative nominale': 'facteur (factor)', 'qualitative ordinale': 'liste ordonnée (enum)',
    'date': 'date (datetime)', 'texte': 'texte (string)', 'identifiant': 'identifiant (id)' };
  let technique = false;
  const reglages = fetch('/api/parametres').then(r => r.json()).then(d => { technique = !!d.valeurs.types_techniques; return d.valeurs; })
    .catch(() => ({}));
  const typeAff = t => technique && TYPES_TECH[t] ? TYPES_TECH[t] : t;
  const post = (path, body) => api(path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {})
  });

  /* Barre d'onglets : un bouton data-t="x" affiche le volet d'id p-x */
  function onglets(id, apres) {
    const barre = document.getElementById(id);
    barre.addEventListener('click', e => {
      const b = e.target.closest('button');
      if (!b) return;
      barre.querySelectorAll('button').forEach(x => x.classList.toggle('on', x === b));
      document.querySelectorAll('.tabpane').forEach(p => p.classList.toggle('on', p.id === 'p-' + b.dataset.t));
      if (apres) apres(b.dataset.t);
    });
  }

  document.getElementById('quitBtn').onclick = async () => {
    if (!confirm('Fermer DST ?')) return;
    try { await post('/api/quitter'); } catch (e) {}
    document.body.innerHTML = '<div style="padding:60px;text-align:center;font:18px system-ui">DST est fermé. Tu peux fermer cet onglet.</div>';
  };

  /* Mémoire légère entre pages (réglages d'écran), jamais indispensable : ignorée si le navigateur la refuse. */
  const memo = (cle, valeur) => {
    try {
      if (valeur === undefined) return JSON.parse(localStorage.getItem('dst.' + cle) || 'null');
      localStorage.setItem('dst.' + cle, JSON.stringify(valeur));
    } catch (e) { /* stockage indisponible : on continue sans */ }
    return null;
  };
  let seuilNa = 25, seuilPerte = 30;
  reglages.then(v => { seuilNa = v.seuil_na_pct; seuilPerte = v.perte_lignes_pct; });
  /* Avertissement quand une analyse écarte beaucoup de lignes (valeurs manquantes) */
  const perte = (ignorees, utilisees) => {
    const total = ignorees + utilisees;
    if (!total || 100 * ignorees / total <= seuilPerte) return '';
    return `<div class="alert" role="alert"><b>${fr(100 * ignorees / total, 0)} % des lignes sont écartées</b> (${fr(ignorees)} sur ${fr(total)}) parce qu'une des variables choisies est vide. Le résultat ne parle que des ${fr(utilisees)} lignes restantes. Retire les variables très incomplètes ou comble-les dans la <a href="verification.html">Vérification</a>.</div>`;
  };
  /* Textes du serveur : le passage entouré de ‹‹ ›› n'est montré qu'en mode avancé */
  const txt = s => String(s).replace(/‹‹(.*?)››/gs, (m, t) => document.body.classList.contains('simple') ? '' : t);
  /* Une page qui calcule fige ses boutons : une bulle l'explique (au bout d'un instant, pour ne pas clignoter sur les actions rapides). */
  let delaiBulle = 0;
  function occupe(on, texte) {
    document.body.classList.toggle('occupe', on);
    clearTimeout(delaiBulle);
    const b = document.getElementById('bulleOccupe');
    if (!on) { if (b) b.hidden = true; return; }
    delaiBulle = setTimeout(() => {
      let el = document.getElementById('bulleOccupe');
      if (!el) { el = document.createElement('div'); el.id = 'bulleOccupe'; el.className = 'bulle-occupe'; el.setAttribute('role', 'status'); document.body.appendChild(el); }
      el.textContent = texte || 'Changement en cours… les boutons se réactivent dans un instant.'; el.hidden = false;
    }, 250);
  }
  window.DST = { confirmer, occupe, txt, perte, api, post, esc, fr, onglets, memo, sante, carte: CARTE, reglages, typeAff, get seuilNa() { return seuilNa; } };

  /* « Pourquoi ce test ? » : les questions posées aux données, et la branche suivie */
  window.DST.arbre = a => {
    if (!a) return '';
    const e = window.DST.esc, n = (txt, cls) => `<div class="noeud ${cls || ''}">${e(txt)}</div>`, fleche = '<div class="fleche">↓</div>';
    const etapes = a.etapes.map(x => `${fleche}<div class="noeud q">${e(x.question)}${x.valeur ? `<div class="small muted">${e(x.valeur)}</div>` : ''}
      <div class="branches"><div class="br ${x.reponse ? 'pris' : ''}"><b>Oui</b><span>${e(x.oui)}</span></div>
      <div class="br ${x.reponse ? '' : 'pris'}"><b>Non</b><span>${e(x.non)}</span></div></div></div>`).join('');
    return `<details class="card" style="margin-top:16px"><summary><b data-aide="arbre-test">Pourquoi ce test ? L'arbre de décision</b></summary>
      <p class="muted small">DST choisit le test en posant ces questions à tes données. La branche orange est celle qu'elles ont suivie.</p>
      <div class="arbre">${n(a.depart, 'depart')}${etapes}${fleche}${n(a.fin, 'fin')}</div></details>`;
  };
})();
