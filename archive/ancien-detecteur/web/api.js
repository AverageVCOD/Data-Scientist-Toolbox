(function () {
  const j = (u, o) => fetch(u, o).then(async r => {
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || ('Erreur ' + r.status));
    return d;
  });
  window.API = {
    /* Retour immédiat au clic : bouton grisé, curseur « attente » et message si le lancement prend du temps */
    run: async (step, params) => {
      const b = document.activeElement, was = b && b.tagName === 'BUTTON' && !b.disabled;
      if (was) b.disabled = true;
      document.body.style.cursor = 'progress';
      const t = setTimeout(() => { try { UI.toast('Lancement en cours…'); } catch (e) {} }, 400);
      try { return await j('/api/run/' + step, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(params) }); }
      finally { clearTimeout(t); document.body.style.cursor = ''; if (was) b.disabled = false; }
    },
    stop: id => j('/api/stop/' + id, { method: 'POST' }),
    state: step => j('/api/state/' + step),
    viz: (id, ver) => j(`/api/models/viz?id=${encodeURIComponent(id)}&version=${encodeURIComponent(ver)}`),
    exemple: (id, ver, langue, graine) => j(`/api/models/exemple?id=${encodeURIComponent(id)}&version=${encodeURIComponent(ver)}&langue=${langue}&graine=${graine}`),
    compare: (langue, source, generateur, axes) => j(`/api/comparaison?langue=${langue}&source=${source}&generateur=${encodeURIComponent(generateur || '')}&axes=${axes.join(',')}`),
    testResult: (id, langue) => j(`/api/tests/${encodeURIComponent(id)}?langue=${langue}`),
    delTrained: id => j('/api/trained/delete', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id }) }),
    job: id => j('/api/job/' + id),
    log: (id, o) => j(`/api/log/${id}?offset=${o}`),
    jobs: () => j('/api/jobs'),
    hf: token => j('/api/hf', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ token }) }),
    data: () => j('/api/data'),
    revue: (langue, n) => j(`/api/annot/revue?langue=${langue}&n=${n || 12}`),
    corriger: (langue, items) => j('/api/annot/corriger', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ langue, items }) }),
    delData: (kind, id) => j('/api/data/delete', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ kind, id }) }),
    conn: fresh => j('/api/conn' + (fresh ? '?fresh=1' : '')),
    connect: b => j('/api/connect', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) }),
    disconnect: () => j('/api/disconnect', { method: 'POST' }),
    test: () => j('/api/test', { method: 'POST' }),
    /* travail en cours pour une étape (pour reprendre le suivi après un rechargement de page) */
    active: async step => (await j('/api/jobs')).find(x => x.step === step && x.status === 'running') || null,
    /* Recopie l'état RÉEL (connexion SSH, GPU, environnement installé) dans DST.conn,
       d'où les pastilles, le bandeau et le verrouillage des boutons (layout.js) le lisent. */
    syncConn: async force => {
      const V = window.DST; if (!V) return null;
      let d;
      try { d = await j('/api/conn' + (force ? '?fresh=1' : '')); }
      catch (e) { d = { on: false, host: '', gpu: '', setup: { env: false, gpu: false } }; }  // serveur local éteint
      const c = V.conn;
      c.on = !!d.on; c.host = d.host || ''; c.gpu = d.gpu || ''; c.mode = d.mode || 'ssh';
      c.setup = Object.assign(c.setup || {}, { env: !!(d.setup && d.setup.env), gpu: !!(d.setup && d.setup.gpu), hf: !!(d.setup && d.setup.hf) });
      c.cpuOnly = !!d.on && !c.gpu;
      c.setup.ollama = !!(d.setup && d.setup.ollama);
      if (d.on && c.setup.ollama) {
        try {
          const m = await j('/api/models');
          c.dlNames = {}; (m.models || []).forEach(o => { const x = V.LLMS.find(y => y.tag && (o.name === y.tag || o.name.startsWith(y.tag + '-'))); if (x) c.dlNames[x.id] = o.name; });
          c.dl = V.LLMS.filter(x => x.tag && (m.models || []).some(o => o.name === x.tag || o.name.startsWith(x.tag + '-'))).map(x => x.id);
        } catch (e) {}
      } else if (!d.on || !c.setup.ollama) c.dl = [];
      if (d.on) { API.syncModels(); API.projectSync(); }
      try { V.save(); } catch (e) {}
      window.dispatchEvent(new Event('dst:conn'));
      if (c.on) await API.syncPipe();
      return d;
    },
    /* Modèles entraînés + variables réelles : lus sur l'instance (état dérivé, H2) */
    syncModels: async (force) => {
      const V = window.DST;
      if (!force && Date.now() - (API._tm || 0) < 60000) return;
      API._tm = Date.now();
      try {
        const t = await j('/api/trained'); V.trained = {};
        (t.models || []).forEach(x => { V.trained[x.id + '/' + x.version] = x; });
        const byLang = {};
        for (const l of ['fr', 'en', 'es', 'de', 'it']) { try { const c = await j('/api/columns?langue=' + l); if (c.ready) byLang[l] = c; } catch (e) {} }
        V.setColumns(byLang);
        window.dispatchEvent(new Event('dst:models'));
      } catch (e) {}
    },
    /* Plan de téléchargement : ce qu'il faut garder (requis) et tout le catalogue (pour supprimer le reste) */
    modelsPlan: () => {
      const V = window.DST, hw = V.hw();
      return {
        keep: V.required().map(id => { const m = V.llm(id); return { id, tag: m.tag, prefer: !hw.vram ? 'q4' : (V.llmPlan(m, (V.gen && V.gen.prec) || 'auto').prec >= 1 ? 'q8' : 'q4') }; }),
        catalogue: V.LLMS.filter(m => m.tag).map(m => ({ id: m.id, tag: m.tag }))
      };
    },
    /* Avancement des étapes = ce qui existe VRAIMENT sur l'instance (fichiers), pas une valeur gardée dans le navigateur. */
    syncPipe: async () => {
      const V = window.DST; if (!V || !V.conn.on) return;
      let d; try { d = await j('/api/data'); } catch (e) { return; }
      const KEY = { humain: 'human', annot: 'annot', ia: 'ia', final: 'clean' };
      const size = b => b >= 1e9 ? (b / 1e9).toLocaleString('fr-FR', { maximumFractionDigits: 1 }) + ' Go' : Math.max(1, Math.round(b / 1e6)) + ' Mo';
      const pipe = {};
      V.LANGS.forEach(l => { pipe[l[0]] = { human: { p: 0, d: '' }, annot: { p: 0, d: '' }, ia: { p: 0, d: '' }, clean: { p: 0, d: '' } }; });
      d.items.forEach(it => {
        const k = KEY[it.cat]; if (!k || !pipe[it.lang] || it.bytes < 4096) return;
        const n = it.texts ? Number(it.texts).toLocaleString('fr-FR') + ' textes' : '';
        pipe[it.lang][k] = { p: 100, d: k === 'clean' ? (n || size(it.bytes)) : size(it.bytes) + (n ? ' · ' + n : ''), n: it.texts || 0, bytes: it.bytes };
      });
      try {
        const st = await j('/api/state/annot'); V.annotRep = {};
        Object.keys(st).forEach(l => { if (st[l].status === 'done' && st[l].report) V.annotRep[l] = st[l].report; });
      } catch (e) {}
      V.pipe = pipe; try { V.save(); } catch (e) {}
      window.dispatchEvent(new Event('dst:pipe'));
    }
  };
  /* ---------- Projet partagé sur l'instance (D61) ---------- */
  const PK = 'dst.projrev.v1';
  let rev = 0, snap = '', pushing = false, tmr = null;
  try { rev = +localStorage.getItem(PK) || 0; } catch (e) {}
  const pdata = () => ({ models: V_().models, archs: V_().archs, runs: V_().runs, tests: V_().tests, axes: V_().axes, split: (V_().gen || {}).split });
  const V_ = () => window.DST;
  const setRev = r => { rev = r; try { localStorage.setItem(PK, String(r)); } catch (e) {} };
  const saveLocal = () => { try { window.DST.saveLocal(); } catch (e) {} };
  const adopt = (p, why) => {
    const V = V_(), d = p.data || {};
    if (!p.data) { setRev(p.rev); snap = ''; return; }
    try { localStorage.setItem('dst.backup.local', JSON.stringify(pdata())); } catch (e) {}
    V.models = d.models || []; V.archs = d.archs || []; V.runs = d.runs || {}; V.tests = d.tests || {}; if (d.axes) V.axes = d.axes; if (d.split) { V.gen = V.gen || {}; V.gen.split = d.split; }
    setRev(p.rev); snap = JSON.stringify(pdata()); saveLocal();
    if (why && window.UI && UI.toast) UI.toast(why);
    if (window.dispatchEvent(new CustomEvent('dst:project', { cancelable: true }))) setTimeout(() => location.reload(), 600);
  };
  const push = async () => {
    if (pushing || !V_().conn.on) return; const data = pdata(), s = JSON.stringify(data); if (s === snap) return;
    pushing = true;
    try {
      const r = await fetch('/api/project', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ base_rev: rev, data, by: 'navigateur' }) });
      if (r.status === 409) adopt(await r.json(), "Quelqu'un d'autre a modifié le projet : sa version est chargée (ta dernière modification n'a pas été enregistrée).");
      else if (r.ok) { setRev((await r.json()).rev); snap = s; }
    } catch (e) {}
    pushing = false;
  };
  API.projectPush = () => { clearTimeout(tmr); tmr = setTimeout(push, 1500); };
  API.projectSync = async () => {
    const V = V_(); if (!V || !V.conn.on || pushing) return;
    try {
      const r = await j('/api/project?rev_only=1');
      if (r.rev === 0) { setRev(0); snap = ''; await push(); return; }                  // instance vide : on y dépose le projet local
      if (r.rev !== rev) { const p = await j('/api/project'); adopt(p, rev ? 'Le projet a été mis à jour par un autre utilisateur.' : "Projet de l'instance chargé (ton ancien projet local est sauvegardé dans ce navigateur)."); }
      else { if (!snap) snap = JSON.stringify(pdata()); await push(); }
    } catch (e) {}
  };
  (() => { const V = V_(); if (!V || V.saveLocal) return; V.saveLocal = V.save; V.save = () => { V.saveLocal(); API.projectPush(); }; })();
  API.syncConn(false);
  setInterval(() => API.syncConn(false), 20000);
  /* Synchronise le verrou GPU de layout.js avec les vrais jobs du serveur */
  setInterval(async () => {
    try {
      const g = (await API.jobs()).find(x => x.gpu && x.status === 'running');
      if (g) localStorage.setItem('dst.gpu.v1', JSON.stringify({ label: g.label, owner: 'server', t: Date.now() }));
      else { const c = JSON.parse(localStorage.getItem('dst.gpu.v1') || 'null'); if (c && c.owner === 'server') localStorage.removeItem('dst.gpu.v1'); }
    } catch (e) {}
  }, 3000);
})();