/* Briques communes des graphiques SVG (histogrammes, nuages de points, barres…).
   Aucune bibliothèque : tout est dessiné à la main à partir des vrais calculs. */
(() => {
  const { esc } = window.DST;
  const nb = x => x == null ? '—' : Number(x).toLocaleString('fr-FR', { maximumSignificantDigits: 4 });
  const W = 440, H = 240, G = 52, D = 12, Hh = 28, B = 36;      /* marges : gauche, droite, haut, bas */
  const ticks = (a, b, n = 5) => {
    const pas0 = (b - a) / n || 1, mag = Math.pow(10, Math.floor(Math.log10(pas0)));
    const pas = [1, 2, 5, 10].map(m => m * mag).find(p => p >= pas0) || mag * 10;
    const t = []; for (let v = Math.ceil(a / pas) * pas; v <= b + 1e-9; v += pas) t.push(+v.toPrecision(12));
    return t;
  };
  const echelle = (a, b, p, q) => v => p + (v - a) / ((b - a) || 1) * (q - p);
  const axes = (sx, sy, xs, ys, lx, ly, h = H) => {
    let s = `<line x1="${G}" y1="${h - B}" x2="${W - D}" y2="${h - B}" stroke="#d8d6d0"/><line x1="${G}" y1="${Hh}" x2="${G}" y2="${h - B}" stroke="#d8d6d0"/>`;
    xs.forEach(v => { s += `<line x1="${sx(v)}" y1="${h - B}" x2="${sx(v)}" y2="${h - B + 4}" stroke="#aaa"/><text x="${sx(v)}" y="${h - B + 17}" text-anchor="middle">${nb(v)}</text>`; });
    ys.forEach(v => { s += `<line x1="${G - 4}" y1="${sy(v)}" x2="${G}" y2="${sy(v)}" stroke="#aaa"/><text x="${G - 7}" y="${sy(v) + 4}" text-anchor="end">${nb(v)}</text>`; });
    return s + `<text x="${(G + W - D) / 2}" y="${h - 4}" text-anchor="middle">${esc(lx)}</text><text transform="translate(12 ${(Hh + h - B) / 2}) rotate(-90)" text-anchor="middle">${esc(ly)}</text>`;
  };
  /* Tout graphique est enveloppé avec deux boutons de téléchargement (SVG, PNG). */
  const svg = (inner, titre, h = H, w = W, meta = '') => `<figure class="fig"><div class="figtitre">${esc(titre)}</div><svg class="graphe" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(titre)}"${meta}>${inner}</svg>`
    + `<figcaption class="figdl">Télécharger : <button class="btn sm" data-dl="svg" title="Image vectorielle, nette à toute taille">SVG</button> <button class="btn sm" data-dl="png" title="Image classique pour un document ou un diaporama">PNG</button> <button class="btn sm" data-edit title="Changer le titre, les libellés et les couleurs">Modifier le graphique</button></figcaption></figure>`;
  const cadre = (inner, titre, h = H) => svg(inner, titre, h);

  const STYLE = 'text{font:12px system-ui,Segoe UI,sans-serif;fill:#6b6e72}';
  function exporter(figure, format) {
    const el = figure.querySelector('svg'), vb = el.viewBox.baseVal, w = vb.width, h = vb.height;
    const copie = el.cloneNode(true);
    /* le titre du graphique est écrit dans l'image exportée, au-dessus du dessin */
    const titre = figure.querySelector('.figtitre') && !figure.querySelector('.figtitre').hidden ? figure.querySelector('.figtitre').textContent : '', haut = titre ? 28 : 0;
    copie.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
    copie.setAttribute('viewBox', `0 ${-haut} ${w} ${h + haut}`);
    copie.setAttribute('width', w); copie.setAttribute('height', h + haut);
    copie.insertAdjacentHTML('afterbegin', `<style>${STYLE}</style><rect x="0" y="${-haut}" width="${w}" height="${h + haut}" fill="#fff"/>`
      + (titre ? `<text x="${w / 2}" y="-9" text-anchor="middle" style="font-weight:700;fill:#242424">${esc(titre)}</text>` : ''));
    const texte = new XMLSerializer().serializeToString(copie);
    const nom = (el.getAttribute('aria-label') || 'graphique').replace(/[^\p{L}\p{N} _-]/gu, '').trim().replace(/ +/g, '-') || 'graphique';
    const telecharger = (blob, ext) => {
      const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = nom + '.' + ext;
      document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    };
    if (format === 'svg') { telecharger(new Blob([texte], { type: 'image/svg+xml' }), 'svg'); return; }
    const img = new Image();
    img.onload = () => {
      const c = document.createElement('canvas'); c.width = w * 2; c.height = (h + haut) * 2;
      const g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height); g.drawImage(img, 0, 0, c.width, c.height);
      c.toBlob(b => telecharger(b, 'png'), 'image/png');
    };
    img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(texte);
  }
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-dl]'); if (b) exporter(b.closest('figure'), b.dataset.dl);
  });


  /* ---------------------------------------------------------------- retouche des graphiques
     La retouche d'un graphique est une petite fiche (titre, libellés, couleurs, éléments gardés ou
     masqués). Elle est enregistrée avec le projet : elle survit au recalcul, l'export SVG/PNG la
     reprend, et le code R la reprend quand le graphique le permet. Appliquer une fiche repart
     toujours du dessin d'origine : le résultat est le même que la fiche soit neuve ou relue. */
  const PALETTES = [['Orange DST', ['#e9872c', '#586880', '#3d9b5a', '#f2c08b', '#bd681b', '#8d6fb0']],
    ['Bleus', ['#2f5d8a', '#5b8fc2', '#9cc1e3', '#1d3b5a', '#7aa6d1', '#c9ddf0']],
    ['Verts', ['#2e7d4f', '#58a878', '#9fd3b2', '#1c4d31', '#7cbf97', '#cdeadb']],
    ['Gris', ['#3a3d41', '#6b6e72', '#9a9da1', '#c4c6c9', '#1f2124', '#e1e2e4']],
    ['Violets', ['#6a4c93', '#8d6fb0', '#b49ccd', '#43306a', '#a086c0', '#d9cce8']]];
  const SANS = new Set(['#f1efe9', '#c9c7c0', '#8a8880', '#e5e3dd', '#d8d6d0', '#aaa', '#aaaaaa', '#fff', '#ffffff', '#6b6e72', '#242424']);
  const hex = c => { c = (c || '').toLowerCase(); if (/^#[0-9a-f]{3}$/.test(c)) c = '#' + [...c.slice(1)].map(x => x + x).join(''); return /^#[0-9a-f]{6}$/.test(c) ? c : null; };
  const MARQUES = 'rect,circle,ellipse,path,polyline,polygon,line';
  const attrCoul = el => { const f = hex(el.getAttribute('fill')) || (el.dataset.c ? hex(el.dataset.c) : null), t = hex(el.getAttribute('stroke')); return f && !SANS.has(f) ? ['fill', f] : t && !SANS.has(t) ? ['stroke', t] : null; };
  const colorees = svg => [...svg.querySelectorAll(MARQUES)].filter(attrCoul);
  const groupes = svg => { const m = new Map(); colorees(svg).forEach(el => { const k = attrCoul(el)[1]; if (!m.has(k)) m.set(k, []); m.get(k).push(el); }); return m; };
  const textes = svg => { const t = [...svg.querySelectorAll('text')]; return { x: t.find(e => e.getAttribute('text-anchor') === 'middle' && !e.getAttribute('transform') && +e.getAttribute('y') > svg.viewBox.baseVal.height - 8), y: t.find(e => (e.getAttribute('transform') || '').includes('rotate(-90)')) }; };
  /* Le contour d'une barre suit sa couleur (même teinte, plus foncée) : on n'a qu'une couleur à
     choisir, et le code R applique la même règle (fonction `assombrir` de exportr_stats.py). */
  const assombrir = c => '#' + [1, 3, 5].map(i => Math.round(parseInt(c.slice(i, i + 2), 16) * 0.8).toString(16).padStart(2, '0')).join('');
  const peindre = (el, c) => {
    const a = attrCoul(el) || (hex(el.getAttribute('fill')) ? ['fill'] : ['stroke']); el.setAttribute(a[0], c);
    const t = hex(el.getAttribute('stroke'));
    if (a[0] === 'fill' && t && !SANS.has(t) && hex(c)) el.setAttribute('stroke', assombrir(hex(c)));
  };
  const cacher = (el, oui) => { if (el) el.style.display = oui ? 'none' : ''; };
  const cle = fig => (document.body.dataset.page || location.pathname) + '|' + fig.querySelector('svg').getAttribute('aria-label');

  /* éléments rangés en lignes (barres horizontales) ou en colonnes (barres verticales) :
     garder certains d'entre eux recale les autres et raccourcit le dessin */
  const rangees = svg => { const m = new Map(); svg.querySelectorAll('[data-k]').forEach(e => m.set(+e.dataset.g, e.dataset.k)); return [...m.entries()].sort((a, b) => a[0] - b[0]); };
  function garder(svg, gardes) {
    const ax = svg.dataset.ax, pas = +svg.dataset.pas, toutes = rangees(svg);
    const place = new Map(); let j = 0;
    toutes.forEach(([g, k]) => { if (gardes.includes(k)) place.set(g, j++); });
    svg.querySelectorAll('[data-g]').forEach(e => {
      const g = +e.dataset.g;
      if (!place.has(g)) { cacher(e, true); return; }
      const d = (place.get(g) - g) * pas, t0 = e.dataset.t0 === undefined ? (e.getAttribute('transform') || '') : e.dataset.t0;
      e.dataset.t0 = t0;
      e.setAttribute('transform', `translate(${ax === 'x' ? d : 0} ${ax === 'y' ? d : 0}) ${t0}`.trim());
    });
    const enMoins = (toutes.length - place.size) * pas, vb = svg.viewBox.baseVal;
    svg.querySelectorAll('[data-bas]').forEach(e => { e.setAttribute('transform', `translate(${ax === 'x' ? -enMoins : 0} ${ax === 'y' ? -enMoins : 0})`); });
    svg.querySelectorAll('[data-lig]').forEach(e => { const k = ax === 'x' ? 'x2' : 'y2'; e.setAttribute(k, +e.getAttribute(k) - enMoins); });
    if (ax === 'y' && enMoins) svg.setAttribute('viewBox', `0 0 ${vb.width} ${vb.height - enMoins}`);
    if (ax === 'x' && enMoins) svg.setAttribute('viewBox', `0 0 ${vb.width - enMoins} ${vb.height}`);
  }

  /* ---------------------------------------------------------------- formes en plus des couleurs
     (dyschromatopsie) : à partir du dessin déjà coloré, chaque couleur reçoit une forme de point, un motif de
     remplissage ou un style de trait. Le premier groupe reste inchangé ; les dégradés (éléments marqués
     data-int : neurones, classes ordonnées) ne sont jamais touchés. De 9 à 16 couleurs les formes deviennent creuses ; au-delà de 16, on s'abstient (case grisée). */
  let formesGlobal = false;
  const POLY = [null,
    (x, y, r) => [[x, y - r * 1.2], [x + r * 1.05, y + r * .85], [x - r * 1.05, y + r * .85]],
    (x, y, r) => [[x - r * .88, y - r * .88], [x + r * .88, y - r * .88], [x + r * .88, y + r * .88], [x - r * .88, y + r * .88]],
    (x, y, r) => [[x, y - r * 1.3], [x + r * 1.3, y], [x, y + r * 1.3], [x - r * 1.3, y]],
    (x, y, r) => { const a = r * 1.2, b = r * .4; return [[x - b, y - a], [x + b, y - a], [x + b, y - b], [x + a, y - b], [x + a, y + b], [x + b, y + b], [x + b, y + a], [x - b, y + a], [x - b, y + b], [x - a, y + b], [x - a, y - b], [x - b, y - b]]; },
    (x, y, r) => [[x - r * 1.05, y - r * .85], [x + r * 1.05, y - r * .85], [x, y + r * 1.2]],
    (x, y, r) => { const p = []; for (let i = 0; i < 10; i++) { const a = Math.PI * i / 5 - Math.PI / 2, q = i % 2 ? r * .55 : r * 1.35; p.push([x + q * Math.cos(a), y + q * Math.sin(a)]); } return p; },
    (x, y, r) => [[x - r * 1.2, y - r * .35], [x - r * .35, y - r * .35], [x - r * .35, y - r * 1.2], [x + r * .35, y - r * 1.2], [x + r * .35, y - r * .35], [x + r * 1.2, y - r * .35], [x + r * 1.2, y + r * .35], [x + r * .35, y + r * .35], [x + r * .35, y + r * 1.2], [x - r * .35, y + r * 1.2], [x - r * .35, y + r * .35], [x - r * 1.2, y + r * .35]].map(([u, v]) => { const dx = u - x, dy = v - y, c = Math.SQRT1_2; return [x + (dx - dy) * c, y + (dx + dy) * c]; })];
  const MAX_FORMES = 16;
  const chemin = pts => 'M' + pts.map(p => p[0].toFixed(1) + ',' + p[1].toFixed(1)).join('L') + 'Z';
  const MOTIFS = [null, 'M0,6L6,0', 'D', 'M0,3L6,3', 'X', 'M3,0L3,6', 'M0,0L6,6', 'C'];   /* D = points, X = quadrillage, C = damier */
  const TRAITS = ['', '7 4', '2 4', '9 4 2 4', '1 5', '14 5'];
  const NS = 'http://www.w3.org/2000/svg';
  const clair = c => { const n = parseInt(c.slice(1), 16); return (0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) > 150; };
  /* Les couleurs qui distinguent des CATÉGORIES de même nature : points entre eux, surfaces (barres, boîtes)
     entre elles, traits entre eux. Un nuage d'une seule couleur avec une droite d'une autre couleur n'a
     rien à distinguer : on n'ajoute alors aucune forme. */
  const petit = e => +e.getAttribute('width') <= 14 && +e.getAttribute('height') <= 14;
  function classes(svg) {
    const g = [...groupes(svg).entries()].map(([c, els]) => [c, els.filter(e => !e.hasAttribute('data-int') && !e.closest('[data-int],[data-info]'))]).filter(([, els]) => els.length);
    const par = { pt: new Map(), surf: new Map(), ligne: new Map() }, de = new Map();
    g.forEach(([c, els]) => {
      const aPoints = els.some(e => e.tagName === 'circle');
      els.forEach(el => {
        const rempli = hex(el.getAttribute('fill')) === c || el.dataset.c === c;
        const cl = el.tagName === 'circle' ? 'pt' : el.tagName === 'rect' && aPoints && rempli && petit(el) ? 'pt'
          : rempli && el.tagName !== 'line' ? 'surf' : hex(el.getAttribute('stroke')) === c ? 'ligne' : null;
        if (!cl) return;
        de.set(el, cl); if (!par[cl].has(c)) par[cl].set(c, []); par[cl].get(c).push(el);
      });
    });
    return { par, de };
  }
  /* Les graphes dont chaque élément porte déjà son nom (boîtes, barres rangées sur un axe) sont marqués
     data-nommes : la couleur n'y est pas le seul repère, les formes n'y apportent rien. */
  const nbDistinguables = svg => { if (svg.hasAttribute('data-nommes')) return 0; const { par } = classes(svg); return Math.max(...Object.values(par).map(m => m.size)); };
  function formes(svg) {
    if (svg.hasAttribute('data-nommes')) return;
    const { par, de } = classes(svg);
    const rang = {}; Object.entries(par).forEach(([cl, m]) => { if (m.size >= 2 && m.size <= MAX_FORMES) rang[cl] = [...m.keys()]; });
    if (!Object.keys(rang).length) return;
    let defs = svg.querySelector('defs'); if (!defs) { defs = document.createElementNS(NS, 'defs'); svg.insertBefore(defs, svg.firstChild); }
    const marques = document.createElementNS(NS, 'g'); marques.setAttribute('data-formes', '1');
    const ajouter = (tag, attrs, parent) => { const e = document.createElementNS(NS, tag); Object.entries(attrs).forEach(([k, v]) => e.setAttribute(k, v)); parent.appendChild(e); return e; };
    const motifs = new Map();
    const points = v => v.filter((_, i) => i % Math.max(1, Math.floor(v.length / 6)) === Math.floor(Math.max(1, Math.floor(v.length / 6)) / 2) % Math.max(1, Math.floor(v.length / 6)));
    [...de.entries()].forEach(([el, cl]) => {
      if (!rang[cl] || !el.parentNode) return;
      const c = [...par[cl].entries()].find(([, els]) => els.includes(el))[0], k = rang[cl].indexOf(c);
      const kf = k % POLY.length, creux = k >= POLY.length, poly = POLY[kf] || POLY[1], dash = TRAITS[k % TRAITS.length];
      const garni = fill => creux ? { fill: '#fff', stroke: fill, 'stroke-width': 1.5 } : { fill };
      const encre = clair(c) ? '#242424' : '#ffffff';
      if (cl === 'pt') {
        const rect = el.tagName === 'rect', w = rect ? +el.getAttribute('width') : 0;
        const x = rect ? +el.getAttribute('x') + w / 2 : +el.getAttribute('cx'), y = rect ? +el.getAttribute('y') + +el.getAttribute('height') / 2 : +el.getAttribute('cy');
        const r = rect ? w / 2 + (kf ? 1 : 0) : +el.getAttribute('r');
        if (!k && !rect) return;
        const p = document.createElementNS(NS, kf ? 'path' : 'circle');
        if (kf) p.setAttribute('d', chemin(poly(x, y, r))); else { p.setAttribute('cx', x); p.setAttribute('cy', y); p.setAttribute('r', r); }
        Object.entries(garni(rect ? c : el.getAttribute('fill'))).forEach(([a, v]) => p.setAttribute(a, v));
        if (!rect) p.setAttribute('fill-opacity', el.getAttribute('fill-opacity') || 1);
        [...el.attributes].forEach(a => { if (a.name === 'data-i') p.setAttribute(a.name, a.value); });
        el.parentNode.replaceChild(p, el);
      } else if (cl === 'surf') {
        if (!k) return;
        const clef = c + '|' + k;
        if (!motifs.has(clef)) {
          const id = `dstm${k}-${c.slice(1)}`, m = MOTIFS[Math.max(1, k % MOTIFS.length)], gras = creux ? 2.4 : 1.6;
          const pat = ajouter('pattern', { id, patternUnits: 'userSpaceOnUse', width: 6, height: 6 }, defs);
          ajouter('rect', { width: 6, height: 6, fill: c }, pat);
          if (m === 'D') ajouter('circle', { cx: 3, cy: 3, r: 1.3, fill: encre, 'fill-opacity': .75 }, pat);
          else if (m === 'X') ajouter('path', { d: 'M0,3L6,3M3,0L3,6', stroke: encre, 'stroke-width': 1.2, 'stroke-opacity': .7 }, pat);
          else if (m === 'C') ajouter('path', { d: 'M0,0H3V3H0ZM3,3H6V6H3Z', fill: encre, 'fill-opacity': .55 }, pat);
          else ajouter('path', { d: m, stroke: encre, 'stroke-width': gras, 'stroke-opacity': .7 }, pat);
          motifs.set(clef, `url(#${id})`);
        }
        el.dataset.c = c; el.setAttribute('fill', motifs.get(clef));
      } else {
        if (k && !el.hasAttribute('stroke-dasharray')) el.setAttribute('stroke-dasharray', dash);
        const marque = (x, y) => k ? ajouter('path', { d: chemin(poly(x, y, 3.4)), fill: c, stroke: '#fff', 'stroke-width': .6, 'pointer-events': 'none' }, marques)
          : ajouter('circle', { cx: x, cy: y, r: 2.6, fill: c, stroke: '#fff', 'stroke-width': .6, 'pointer-events': 'none' }, marques);
        if (el.tagName === 'polyline') points(el.getAttribute('points').trim().split(/\s+/).map(q => q.split(',').map(Number))).forEach(([x, y]) => marque(x, y));
        else if (el.tagName === 'line') marque((+el.getAttribute('x1') + +el.getAttribute('x2')) / 2, (+el.getAttribute('y1') + +el.getAttribute('y2')) / 2);
      }
    });
    if (marques.childNodes.length) svg.appendChild(marques);
  }
  const formesVoulues = spec => spec.formes === undefined ? formesGlobal : !!spec.formes;

  function appliquer(fig, spec) {
    const svg = fig.querySelector('svg'), titre = fig.querySelector('.figtitre');
    svg.innerHTML = fig._orig.svg; svg.setAttribute('viewBox', fig._orig.vb); titre.textContent = fig._orig.titre;
    const marques = colorees(svg);
    if (spec.garder && svg.dataset.ax) garder(svg, spec.garder);
    const g = groupes(svg);
    Object.entries(spec.couleurs || {}).forEach(([ancienne, nouvelle]) => (g.get(ancienne) || []).forEach(el => peindre(el, nouvelle)));
    (spec.un || []).forEach(u => { if (marques[u.i]) peindre(marques[u.i], u.c); });
    const tx = textes(svg);
    if (spec.titre != null) titre.textContent = spec.titre;
    if (spec.x != null && tx.x) tx.x.textContent = spec.x;
    if (spec.y != null && tx.y) tx.y.textContent = spec.y;
    const m = spec.masquer || {};
    titre.hidden = !!m.titre; cacher(tx.x, m.x); cacher(tx.y, m.y);
    svg.querySelectorAll('[data-etiq]').forEach(e => cacher(e, m.valeurs === true));
    if (m.valeurs === false && !svg.querySelector('[data-etiq]')) ajouterValeurs(svg);
    svg.querySelectorAll('[data-info]').forEach(e => e.setAttribute('display', (m.infos || []).includes(e.dataset.info) ? 'none' : ''));
    if (formesVoulues(spec)) formes(svg);
  }
  /* « Afficher les valeurs » : écrit au bout des barres le nombre qu'elles représentent */
  function ajouterValeurs(svg) {
    svg.querySelectorAll('[data-lbl]').forEach(r => {
      if (r.style.display === 'none') return;
      const x = +r.getAttribute('x'), y = +r.getAttribute('y'), w = +r.getAttribute('width'), h = +r.getAttribute('height');
      const t = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      const horiz = svg.dataset.ax === 'y' || w > h * 1.5;
      t.setAttribute('x', horiz ? x + w + 4 : x + w / 2); t.setAttribute('y', horiz ? y + h / 2 + 4 : y - 4);
      t.setAttribute('text-anchor', horiz ? 'start' : 'middle'); t.textContent = r.dataset.lbl;
      const tr = r.getAttribute('transform'); if (tr) t.setAttribute('transform', tr);
      svg.appendChild(t);
    });
  }

  let fiches = null; const lire = () => fiches || (fiches = fetch('/api/graphiques').then(r => r.json()).catch(() => ({})));
  let regles = null; const reglages = () => regles || (regles = fetch('/api/parametres').then(r => r.json()).then(d => d.valeurs).catch(() => ({})));
  const enregistrer = (fig, brute) => {
    const spec = { ...(brute || {}) };
    ['masquer', 'couleurs', 'un', 'garder'].forEach(k => { const v = spec[k]; if (v && (Array.isArray(v) ? !v.length : !Object.keys(v).length)) delete spec[k]; });
    if (spec.formes === formesGlobal) delete spec.formes;
    const vide = !Object.keys(spec).length;
    lire().then(f => { if (vide) delete f[cle(fig)]; else f[cle(fig)] = spec; });
    fetch('/api/graphiques', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ cle: cle(fig), spec: vide ? null : spec }) }).catch(() => {});
  };
  /* à chaque graphique qui apparaît : on retient son dessin d'origine et on lui applique sa fiche */
  function preparer(fig) {
    if (fig._orig || !fig.querySelector('svg') || !fig.querySelector('.figtitre')) return;
    const svg = fig.querySelector('svg');
    fig._orig = { svg: svg.innerHTML, vb: svg.getAttribute('viewBox'), titre: fig.querySelector('.figtitre').textContent };
    Promise.all([lire(), reglages()]).then(([f, cfg]) => {
      formesGlobal = !!cfg.graphiques_formes; const s = f[cle(fig)];
      if (s) fig._spec = s;
      if (s || formesGlobal) appliquer(fig, s || {});
    });
  }
  const verifier = () => document.querySelectorAll('figure.fig').forEach(preparer);
  new MutationObserver(verifier).observe(document.body, { childList: true, subtree: true });
  verifier();

  async function panneau(fig) {
    preparer(fig);
    const svg = fig.querySelector('svg'), spec = fig._spec = fig._spec || {}, cfg = await reglages();
    const tx0 = (() => { const c = svg.cloneNode(true); c.innerHTML = fig._orig.svg; return textes(c); })();
    const gr = [...groupes((() => { const c = svg.cloneNode(true); c.innerHTML = fig._orig.svg; return c; })()).entries()].slice(0, 13);
    const nFormes = nbDistinguables((() => { const c = svg.cloneNode(true); c.innerHTML = fig._orig.svg; return c; })());
    const formesOk = nFormes >= 2 && nFormes <= MAX_FORMES;
    const rg = (() => { const c = svg.cloneNode(true); c.innerHTML = fig._orig.svg; return rangees(c); })();
    const infos = [...new Set([...fig._orig.svg.matchAll(/data-info="([^"]+)"/g)].map(x => x[1]))];
    const aValeurs = !!(svg.querySelector('[data-etiq]') || fig._orig.svg.includes('data-lbl'));
    const fixe = svg.dataset.fixe === '1' && !cfg.forcer_graphiques;
    const m = spec.masquer = spec.masquer || {};
    const p = document.createElement('div'); p.className = 'figedit';
    const raison = fixe ? ' title="Sans cela le graphique devient illisible. Active « Forcer les modifications de graphiques » dans les Paramètres pour le faire malgré tout."' : '';
    p.innerHTML = `<div class="fe-grid">
      <label class="small">Titre <input type="text" data-fe="titre" value="${esc(spec.titre != null ? spec.titre : fig._orig.titre)}"></label>
      ${tx0.x ? `<label class="small">Axe horizontal <input type="text" data-fe="x" value="${esc(spec.x != null ? spec.x : tx0.x.textContent)}"></label>` : ''}
      ${tx0.y ? `<label class="small">Axe vertical <input type="text" data-fe="y" value="${esc(spec.y != null ? spec.y : tx0.y.textContent)}"></label>` : ''}</div>
      <div class="small" style="margin-top:8px"><b>Afficher</b>
        <label${raison}><input type="checkbox" data-fm="titre" ${m.titre ? '' : 'checked'} ${fixe ? 'disabled' : ''}> le titre</label>
        ${tx0.x ? `<label${raison}><input type="checkbox" data-fm="x" ${m.x ? '' : 'checked'} ${fixe ? 'disabled' : ''}> le titre de l'axe horizontal</label>` : ''}
        ${tx0.y ? `<label${raison}><input type="checkbox" data-fm="y" ${m.y ? '' : 'checked'} ${fixe ? 'disabled' : ''}> le titre de l'axe vertical</label>` : ''}
        ${aValeurs ? `<label><input type="checkbox" data-fm="valeurs" ${svg.querySelector('[data-etiq]') ? (m.valeurs !== true ? 'checked' : '') : (m.valeurs === false ? 'checked' : '')}> les valeurs sur le graphique</label>` : ''}
        ${infos.map(n => `<label><input type="checkbox" data-fi="${esc(n)}" ${(m.infos || []).includes(n) ? '' : 'checked'}> ${esc(n.charAt(0).toLowerCase() + n.slice(1))}</label>`).join('')}</div>
      ${rg.length > 1 && svg.dataset.ax ? `<div class="small" style="margin-top:8px"><b>Éléments affichés</b> <label>garder les <input type="number" min="1" max="${rg.length}" value="${(spec.garder || rg).length}" data-fe-top style="width:64px"> premiers</label>
        <button class="btn sm" data-fe-tous>Tous</button></div><div class="fe-coul">${rg.map(([g, k]) => `<label class="small"><input type="checkbox" data-fe-k="${esc(k)}" ${!spec.garder || spec.garder.includes(k) ? 'checked' : ''}> ${esc(k)}</label>`).join('')}</div>` : ''}
      ${gr.length ? `<div class="small" style="margin-top:8px"><b>Couleurs</b></div><div class="fe-coul">${gr.map(([c], i) => `<label class="small"><input type="color" data-fe-coul="${c}" value="${(spec.couleurs || {})[c] || c}" aria-label="Couleur ${i + 1}"> ${i + 1}</label>`).join('')}</div>` : ''}
      <div class="small" style="margin-top:8px"><label title="${formesOk ? 'Ajoute une forme (symbole, motif, trait) à chaque couleur, pour que le graphique reste lisible en noir et blanc ou malgré une dyschromatopsie.' : nFormes < 2 ? 'Les couleurs de ce graphique ne séparent pas des catégories de même nature (par exemple un nuage et sa droite) : une forme n\'apporterait rien.' : `Ce graphique a ${nFormes} couleurs différentes : au-delà de ${MAX_FORMES}, les formes deviendraient illisibles. Réduis le nombre d\'éléments (« Éléments affichés ») ou regroupe des modalités.`}"><input type="checkbox" data-fo="formes" ${formesOk && formesVoulues(spec) ? 'checked' : ''} ${formesOk ? '' : 'disabled'}> <b>Formes en plus des couleurs</b> (dyschromatopsie, daltonisme…)</label></div>
      <div class="small" style="margin-top:8px"><b>Palettes</b> ${PALETTES.map(([n], i) => `<button class="btn sm" data-fe-pal="${i}">${n}</button>`).join(' ')}</div>
      <div class="small" style="margin-top:8px"><b>Colorer un seul élément</b> (une barre, un point…) : choisis la couleur, active, puis clique sur l'élément.
        <input type="color" data-fe="un" value="#e9872c" aria-label="Couleur de l'élément"> <button class="btn sm" data-fe-un>Cliquer sur un élément</button></div>
      <div style="margin-top:8px"><button class="btn sm" data-fe-init>Revenir au graphique d'origine</button> <button class="btn sm" data-fe-fermer>Fermer</button></div>`;
    fig.appendChild(p);
    const un = p.querySelector('[data-fe="un"]'), bouton = p.querySelector('[data-fe-un]');
    let actif = false;
    const mode = v => { actif = v; svg.classList.toggle('figclic', v); bouton.textContent = v ? 'Clique sur l\'élément… (annuler)' : 'Cliquer sur un élément'; };
    const maj = () => { appliquer(fig, spec); enregistrer(fig, spec); };
    p.addEventListener('input', e => {
      const t = e.target;
      if (t.dataset.fe === 'titre' || t.dataset.fe === 'x' || t.dataset.fe === 'y') spec[t.dataset.fe] = t.value;
      else if (t.dataset.feCoul) { spec.couleurs = spec.couleurs || {}; spec.couleurs[t.dataset.feCoul] = t.value; }
      else if (t.dataset.feTop != null) { const n = Math.max(1, Math.min(rg.length, +t.value || 1)); spec.garder = rg.slice(0, n).map(r => r[1]); p.querySelectorAll('[data-fe-k]').forEach(c => { c.checked = spec.garder.includes(c.dataset.feK); }); }
      else return;
      maj();
    });
    p.addEventListener('change', e => {
      const t = e.target;
      if (t.dataset.fo) { spec.formes = t.checked; maj(); } else if (t.dataset.fi) {
        const hors = (m.infos || []).filter(n => n !== t.dataset.fi);
        if (t.checked) { if (hors.length) m.infos = hors; else delete m.infos; } else m.infos = [...hors, t.dataset.fi];
        maj();
      } else if (t.dataset.fm) {
        if (t.dataset.fm === 'valeurs') {
          if (svg.querySelector('[data-etiq]')) { if (t.checked) delete m.valeurs; else m.valeurs = true; }
          else if (t.checked) m.valeurs = false; else delete m.valeurs;
        } else if (t.checked) delete m[t.dataset.fm]; else m[t.dataset.fm] = true;
        maj();
      } else if (t.dataset.feK != null) {
        spec.garder = rg.map(r => r[1]).filter(k => p.querySelector(`[data-fe-k="${CSS.escape(k)}"]`).checked);
        if (spec.garder.length === rg.length) delete spec.garder;
        maj();
      }
    });
    p.addEventListener('click', e => {
      const b = e.target.closest('button'); if (!b) return;
      if (b.dataset.fePal != null) {
        const pal = PALETTES[+b.dataset.fePal][1]; spec.couleurs = {}; spec.un = [];
        gr.forEach(([c], i) => { spec.couleurs[c] = pal[i % pal.length]; });
        p.querySelectorAll('[data-fe-coul]').forEach(c => { c.value = spec.couleurs[c.dataset.feCoul]; });
        maj();
      } else if (b.hasAttribute('data-fe-tous')) { delete spec.garder; p.querySelectorAll('[data-fe-k]').forEach(c => { c.checked = true; }); maj(); }
      else if (b.hasAttribute('data-fe-un')) mode(!actif);
      else if (b.hasAttribute('data-fe-init')) { fig._spec = {}; appliquer(fig, {}); enregistrer(fig, null); p.remove(); panneau(fig); }
      else if (b.hasAttribute('data-fe-fermer')) { mode(false); p.remove(); }
    });
    /* en mode « cliquer sur un élément », l'élément sous la souris est mis en évidence (et lui seul :
       ceux qu'on ne peut pas colorer ne réagissent pas) */
    const survol = e => {
      svg.querySelectorAll('.figsurvol').forEach(x => x.classList.remove('figsurvol'));
      const el = actif && e.type === 'mouseover' ? e.target.closest(MARQUES) : null;
      if (el && svg.contains(el) && colorees(svg).includes(el)) el.classList.add('figsurvol');
    };
    svg.addEventListener('mouseover', survol); svg.addEventListener('mouseleave', survol);
    svg.addEventListener('click', e => {
      if (!actif) return;
      const el = e.target.closest(MARQUES); if (!el || !svg.contains(el) || !colorees(svg).includes(el)) return;
      const i = colorees(svg).indexOf(el), t = el.dataset.g != null ? svg.querySelector(`[data-k][data-g="${el.dataset.g}"]`) : null;
      spec.un = (spec.un || []).filter(u => u.i !== i).concat({ i, c: un.value, k: t ? t.dataset.k : null }); mode(false); maj();
    });
  }
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-edit]'); if (!b) return;
    const f = b.closest('figure'), ouvert = f.querySelector('.figedit');
    if (ouvert) ouvert.remove(); else panneau(f);
  });

  /* Redessine un graphique déjà affiché (zoom, déplacement) sans fermer son panneau « Modifier le
     graphique » : le nouveau dessin devient le dessin d'origine, puis la retouche est réappliquée. */
  function redessiner(fig, inner, vb) {
    const svg = fig.querySelector('svg');
    svg.innerHTML = inner; svg.setAttribute('viewBox', vb);
    fig._orig = { svg: inner, vb, titre: fig._orig ? fig._orig.titre : fig.querySelector('.figtitre').textContent };
    if (fig._spec || formesGlobal) appliquer(fig, fig._spec || {});
  }

  window.GRAPHES = { redessiner, nb, W, H, G, D, Hh, B, ticks, echelle, axes, cadre, svg, exporter };
})();
