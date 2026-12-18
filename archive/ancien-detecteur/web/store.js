/* Données partagées entre les pages Modèles, Architectures et Accueil.
   Maquette : tout est gardé dans le navigateur (localStorage). Les vrais scripts liront/écriront des fichiers JSON équivalents. */
(function () {
  const FAM = [
    { id: 'stats', label: 'Statistiques du texte', desc: 'longueur des phrases, richesse du vocabulaire', n: 32,
      names: ['Longueur moyenne des phrases', 'Écart-type de la longueur des phrases', 'Richesse du vocabulaire (TTR)', 'Longueur moyenne des mots', 'Part de mots rares', 'Nombre de paragraphes'] },
    { id: 'ponct', label: 'Ponctuation & mise en forme', desc: 'virgules, majuscules, listes', n: 18,
      names: ['Virgules par phrase', 'Points-virgules', "Points d'exclamation", 'Part de majuscules', 'Listes à puces', 'Guillemets'] },
    { id: 'ppl', label: 'Perplexité', desc: 'le texte est-il trop « prévisible » ?', n: 12,
      names: ['Perplexité moyenne', 'Perplexité minimale', 'Perplexité maximale', 'Écart-type de la perplexité'] },
    { id: 'burst', label: 'Variabilité (burstiness)', desc: 'alternance de phrases courtes et longues', n: 9,
      names: ['Burstiness des phrases', 'Burstiness de la perplexité', 'Variation du rythme', 'Pics de longueur de phrase'] },
    { id: 'ton', label: 'Indices de registre', desc: 'marques de langue : formel, familier…', n: 40,
      names: ['Score de formalité', 'Score de familiarité', 'Part de pronoms personnels', 'Formules de politesse', "Marques d'émotion"] },
    { id: 'ngram', label: 'Répétitions (n-grammes)', desc: 'mots et expressions qui reviennent', n: 44,
      names: ['Bigrammes répétés', 'Trigrammes répétés', 'Débuts de phrases répétés', 'Mots de liaison fréquents'] }
  ];
  const ACTS = [
    ['linear', 'Linéaire (identité)', "Ne change rien aux valeurs. Rarement utile dans une couche cachée."],
    ['relu', 'ReLU', 'Laisse passer le positif, coupe le négatif. Le choix par défaut des couches cachées.'],
    ['leaky', 'Leaky ReLU', 'Comme ReLU, mais laisse passer un tout petit peu de négatif : évite les neurones « morts ».'],
    ['sigmoid', 'Sigmoïde', 'Écrase les valeurs entre 0 et 1. Plutôt pour des signaux de type oui/non.'],
    ['tanh', 'Tangente hyperbolique', 'Écrase les valeurs entre −1 et 1, centrée sur 0.']
  ];
  const AXES_SEED = () => [
    { id: 'type', label: 'Type de texte', on: true, desc: 'Quel genre de document est-ce ?', classes: ['article', 'forum', 'blog', 'e-mail', 'avis', 'dissertation'] },
    { id: 'ton', label: 'Ton', on: true, desc: 'Quelle tonalité générale ?', classes: ['formel', 'familier', 'neutre'] },
    { id: 'intention', label: 'Intention', on: false, desc: "Que cherche l'auteur ?", classes: ['informer', 'convaincre', 'raconter', 'demander'] },
    { id: 'sentiment', label: 'Sentiment', on: false, desc: 'Opinion exprimée', classes: ['positif', 'négatif', 'neutre'] },
    { id: 'sujet', label: 'Thème', on: false, desc: 'De quoi parle le texte ?', classes: ['actualité', 'technologie', 'santé', 'sport', 'cuisine', 'loisirs'] }
  ];
  const E = () => ({ p: 0, d: '' }), P = (p, d) => ({ p, d });
  const PIPE_SEED = () => ({
    fr: { human: P(100, '10,0 Go'), annot: P(100, '100 000 textes analysés'), ia: P(100, '2 400 000 textes'), clean: P(100, '3 378 003 textes') },
    en: { human: P(100, '10,0 Go'), annot: E(), ia: E(), clean: E() },
    es: { human: P(100, '10,0 Go'), annot: E(), ia: E(), clean: E() },
    de: { human: P(87, '8,7 Go'), annot: E(), ia: E(), clean: E() },
    it: { human: E(), annot: E(), ia: E(), clean: E() }
  });
  /* Répartition mesurée sur les textes humains (valeurs fictives de la maquette) */
  const DIST_SEED = {
    type: { article: .27, forum: .24, blog: .19, 'e-mail': .08, avis: .15, dissertation: .07 },
    ton: { formel: .31, familier: .36, neutre: .33 },
    intention: { informer: .41, convaincre: .17, raconter: .26, demander: .16 },
    sentiment: { positif: .29, 'négatif': .22, neutre: .49 },
    sujet: { 'actualité': .22, technologie: .15, 'santé': .12, sport: .18, cuisine: .13, loisirs: .20 }
  };
  const LEN_SEED = { bins: ['< 50 mots', '50–100', '100–200', '200–400', '400–800', '> 800'], share: [.14, .21, .27, .22, .12, .04], mean: 231, median: 158 };
  const BASES = ['Transformer multilingue (petit)', 'Transformer multilingue (base)'];
  const LANGS = [['fr', 'Français'], ['en', 'Anglais'], ['es', 'Espagnol'], ['de', 'Allemand'], ['it', 'Italien']];

  const HI = ['humain', 'IA'];

  /* v1 : nouvelles clés (les anciennes contenaient les données de démonstration de la bêta) */
  const KM = 'dst.models.v3', KA = 'dst.archs.v3', KT = 'dst.tests.v3', KX = 'dst.axes.v2', KP = 'dst.pipe.v2', KC = 'dst.conn.v2', KR = 'dst.runs.v2', KG = 'dst.gen.v2';
  const rd = (k, d) => { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d(); } catch (e) { return d(); } };
  const wr = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} };


  /* ---------- Connexion OVH (maquette : tout est fictif) ---------- */
  const CONN_SEED = () => ({ on: true, mode: 'api', project: 'veria-projet', instance: 'veria-rtx5000', gpu: 'Quadro RTX 5000 · 16 Go', hw: { gpu: 'Quadro RTX 5000', vram: 16, ram: 28, vcpu: 4, disk: 400, bw: 448, rambw: 31 }, dl: ['qwen3-8b', 'gemma3-4b'], flavor: 'rtx5000-28', region: 'GRA11 (Gravelines)', host: '51.xxx.xxx.12', setup: { gpu: true, env: true, hf: true, models: true }, eurHour: 1.5, autoSleep: false });
  const GEN_SEED = () => ({ models: {}, ratio: 1.2, prec: 'auto', annot: {} });

  /* ---------- Catalogue des générateurs LOCAUX ----------
     total / active : milliards de paramètres (MoE : la mémoire suit le total, la vitesse suit l'actif). Indicatif : à confirmer au moment du script. */
  const LLMS = [
    { id: 'qwen3-4b', fam: 'qwen', grp: 'Qwen 3', name: 'Qwen 3 · 4B', total: 4, active: 4, gen: .2, think: true },
    { id: 'qwen3-8b', fam: 'qwen', grp: 'Qwen 3', name: 'Qwen 3 · 8B', total: 8, active: 8, gen: .2, think: true },
    { id: 'qwen3-14b', fam: 'qwen', grp: 'Qwen 3', name: 'Qwen 3 · 14B', total: 14, active: 14, gen: .2, think: true },
    { id: 'qwen35-08b', fam: 'qwen', grp: 'Qwen 3.5', name: 'Qwen 3.5 · 0,8B', total: .8, active: .8, gen: .5, think: true },
    { id: 'qwen35-2b', fam: 'qwen', grp: 'Qwen 3.5', name: 'Qwen 3.5 · 2B', total: 2, active: 2, gen: .5, think: true },
    { id: 'qwen35-4b', fam: 'qwen', grp: 'Qwen 3.5', name: 'Qwen 3.5 · 4B', total: 4, active: 4, gen: .5, think: true },
    { id: 'qwen35-9b', fam: 'qwen', grp: 'Qwen 3.5', name: 'Qwen 3.5 · 9B', total: 9, active: 9, gen: .5, think: true },
    { id: 'qwen36-27b', fam: 'qwen', grp: 'Qwen 3.6', name: 'Qwen 3.6 · 27B', total: 27, active: 27, gen: .6, think: true },
    { id: 'qwen36-35b', fam: 'qwen', grp: 'Qwen 3.6', name: 'Qwen 3.6 · 35B-A3B (MoE)', total: 35, active: 3, moe: true, gen: .6, think: true },
    { id: 'gemma3-4b', fam: 'gemma', grp: 'Gemma 3', name: 'Gemma 3 · 4B', total: 4, active: 4, gen: .2, access: 'licence à accepter' },
    { id: 'gemma3-12b', fam: 'gemma', grp: 'Gemma 3', name: 'Gemma 3 · 12B', total: 12, active: 12, gen: .2, access: 'licence à accepter' },
    { id: 'gemma3-27b', fam: 'gemma', grp: 'Gemma 3', name: 'Gemma 3 · 27B', total: 27, active: 27, gen: .2, access: 'licence à accepter' },
    { id: 'gemma4-e4b', fam: 'gemma', grp: 'Gemma 4', name: 'Gemma 4 · E4B', total: 4, active: 4, gen: .5 },
    { id: 'gemma4-12b', fam: 'gemma', grp: 'Gemma 4', name: 'Gemma 4 · 12B', total: 12, active: 12, gen: .5 },
    { id: 'gemma4-26b', fam: 'gemma', grp: 'Gemma 4', name: 'Gemma 4 · 26B (MoE)', total: 26, active: 4, moe: true, gen: .5 },
    { id: 'gemma4-31b', fam: 'gemma', grp: 'Gemma 4', name: 'Gemma 4 · 31B', total: 31, active: 31, gen: .5 },
    { id: 'llama32-3b', fam: 'autre', grp: 'Autres familles', name: 'Llama 3.2 · 3B', total: 3, active: 3, gen: .1, access: 'licence à accepter' },
    { id: 'llama31-8b', fam: 'autre', grp: 'Autres familles', name: 'Llama 3.1 · 8B', total: 8, active: 8, gen: .1, access: 'licence à accepter' },
    { id: 'mistral-nemo', fam: 'autre', grp: 'Autres familles', name: 'Mistral Nemo · 12B', total: 12, active: 12, gen: .2 },
    { id: 'mistral-small', fam: 'autre', grp: 'Autres familles', name: 'Mistral Small · 24B', total: 24, active: 24, gen: .3 },
    { id: 'phi4-14b', fam: 'autre', grp: 'Autres familles', name: 'Phi-4 · 14B', total: 14, active: 14, gen: .2 },
    { id: 'smollm2-360m', fam: 'petit', grp: 'Très petits (bas de l\'échelle)', name: 'SmolLM2 · 360M', total: .36, active: .36, gen: 0 }
  ];
  /* Identifiant Ollama (bibliothèque officielle, vérifié le 30/11/2026). Les licences Gemma/Llama passent par Ollama :
     plus besoin de compte Hugging Face pour les modèles. */
  const TAGS = { 'qwen3-4b': 'qwen3:4b', 'qwen3-8b': 'qwen3:8b', 'qwen3-14b': 'qwen3:14b',
    'qwen35-08b': 'qwen3.5:0.8b', 'qwen35-2b': 'qwen3.5:2b', 'qwen35-4b': 'qwen3.5:4b', 'qwen35-9b': 'qwen3.5:9b',
    'qwen36-27b': 'qwen3.6:27b', 'qwen36-35b': 'qwen3.6:35b-a3b',
    'gemma3-4b': 'gemma3:4b', 'gemma3-12b': 'gemma3:12b', 'gemma3-27b': 'gemma3:27b',
    'gemma4-e4b': 'gemma4:e4b', 'gemma4-12b': 'gemma4:12b', 'gemma4-26b': 'gemma4:26b', 'gemma4-31b': 'gemma4:31b',
    'llama32-3b': 'llama3.2:3b', 'llama31-8b': 'llama3.1:8b', 'mistral-nemo': 'mistral-nemo:12b',
    'mistral-small': 'mistral-small:24b', 'phi4-14b': 'phi4:14b', 'smollm2-360m': 'smollm2:360m' };
  LLMS.forEach(m => { m.tag = TAGS[m.id]; delete m.access; });
  const FAMLAB = { qwen: 'Qwen', gemma: 'Gemma', autre: 'Autres', petit: 'Très petits' };

  const V = { FAM, ACTS, BASES, LANGS, HI, LLMS, FAMLAB, GPU: 16 };
  V.models = []; V.archs = [];
  V.save = () => { wr(KM, V.models); wr(KA, V.archs); wr(KT, V.tests); wr(KX, V.axes); wr(KP, V.pipe); wr(KC, V.conn); wr(KR, V.runs); wr(KG, V.gen); };
  /* Projet vierge : v1 démarre sans aucune donnée de démonstration. */
  const blankPipe = () => { const p = {}; LANGS.forEach(l => p[l[0]] = { human: E(), annot: E(), ia: E(), clean: E() }); return p; };
  const blankConn = () => Object.assign(CONN_SEED(), { on: false, setup: { gpu: false, env: false, hf: false, models: false }, dl: [] });
  /* Répartition mesurée sur les textes humains (fictive). Classe absente de la table → part égale. */
  /* Résultats réels de l'annotation (rapport écrit par annoterTextes.py), renseignés par API.syncPipe */
  V.annotRep = {};
  V.curLang = 'fr';   // langue affichée par la page (les pages la mettent à jour)
  V.rep = lang => V.annotRep[lang || V.curLang] || null;   // JAMAIS le rapport d'une autre langue
  Object.defineProperty(V, 'LEN', { get: () => { const r = V.rep(); return r && r.len && r.len.share ? r.len : LEN_SEED; } });
  V.humanDist = axId => { const ax = V.axis(axId); if (!ax) return {}; const r = V.rep(), d = r && r.dist && r.dist[axId], o = {}; ax.classes.forEach(c => o[c] = d ? (d[c] || 0) : 0); return o; };
  /* Jeux de sorties proposés dans l'éditeur de modèle : humain/IA + chaque étiquette d'annotation active */
  Object.defineProperty(V, 'PRESETS', { get: () => [['hi', 'Humain / IA', HI.slice()], ...V.axes.filter(a => a.on).map(a => ['ax_' + a.id, a.label, a.classes.slice()])] });
  V.axis = id => V.axes.find(a => a.id === id);
  V.setStep = (lang, key, p, d) => { V.pipe[lang] = V.pipe[lang] || {}; V.pipe[lang][key] = { p: Math.max(0, Math.min(100, Math.round(p))), d: d || '' }; V.save(); };
  V.uid = p => p + Math.random().toString(36).slice(2, 8);
  /* Id de modèle en camelCase sans accent (D50) : « Détection par statistiques » → modeleDetectionParStatistiques */
  V.idFromName = name => {
    const w = String(name || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^A-Za-z0-9]+/g, ' ').trim().split(' ').filter(Boolean);
    let id = 'modele' + w.map(x => x.charAt(0).toUpperCase() + x.slice(1)).join('');
    id = id.slice(0, 50) || 'modele'; let k = 2, base = id;
    while (V.models.some(m => m.id === id) || Object.keys(V.trained || {}).some(x => x.startsWith(id + '/'))) id = base + k++;
    return id;
  };
  V.model = id => V.models.find(m => m.id === id);
  V.fam = id => FAM.find(f => f.id === id);
  /* Variables RÉELLES (D45) : colonnes de meta.json écrites par la préparation, par famille */
  const pretty = (c, fid) => { const t = c.replace(new RegExp('^' + fid + '_'), '').replace(/_p1000$/, ' (pour 1000 mots)').replace(/_/g, ' '); return t.charAt(0).toUpperCase() + t.slice(1); };
  V.famVars = f => (f.cols || []).map(c => ({ id: c, label: pretty(c, f.id) }));
  V.colInfo = { ready: false, texts: null };
  V.setColumns = (byLang) => {
    FAM.forEach(f => { f.cols = []; f.soon = f.id === 'ppl'; });
    Object.values(byLang).forEach(d => { if (d && d.ready) Object.keys(d.families || {}).forEach(k => { const f = FAM.find(x => x.id === k); if (f) d.families[k].forEach(c => { if (!f.cols.includes(c)) f.cols.push(c); }); }); });
    FAM.forEach(f => { f.n = f.cols.length; });
    V.colInfo = { ready: Object.values(byLang).some(d => d && d.ready), texts: (Object.values(byLang).find(d => d && d.ready) || {}).texts || null };
  };
  FAM.forEach(f => { f.cols = []; f.n = 0; f.soon = f.id === 'ppl'; });
  V.fr = n => Number(n).toLocaleString('fr-FR');
  V.langName = c => (LANGS.find(l => l[0] === c) || [c, c])[1];
  V.actLabel = id => id === 'softmax' ? 'Softmax' : (ACTS.find(a => a[0] === id) || [0, id])[1];

  /* ---------- Liens propres à l'architecture ---------- */
  V.ups = (a, id) => (a && a.ins && a.ins[id]) || [];
  V.setUps = (a, id, list) => { a.ins = a.ins || {}; if (list.length) a.ins[id] = list; else delete a.ins[id]; };
  V.archModels = a => a.stages.flatMap(s => s.models).map(V.model).filter(Boolean);
  V.stageOf = (a, id) => a.stages.findIndex(s => s.models.includes(id));
  V.usedBy = (a, id) => V.archModels(a).filter(m => V.ups(a, m.id).includes(id));
  V.archsUsing = id => V.archs.filter(a => a.stages.some(s => s.models.includes(id)));
  V.dependsOn = (a, mid, bid, seen) => { seen = seen || new Set(); if (seen.has(mid)) return false; seen.add(mid); return V.ups(a, mid).some(u => u === bid || V.dependsOn(a, u, bid, seen)); };

  /* Tailles : entrée = variables du texte + sorties (softmax) des modèles amont DANS CETTE ARCHITECTURE */
  V.upstreamSize = (m, a) => V.ups(a, m.id).reduce((s, id) => { const d = V.model(id); return s + (d ? d.outputs.length : 0); }, 0);
  V.varBased = m => m.kind !== 'finetune';
  V.isTree = m => m.kind === 'cart' || m.kind === 'forest' || m.kind === 'boost';
  V.inSize = (m, a) => V.varBased(m) ? m.in.vars.length + V.upstreamSize(m, a) : 0;
  V.sizes = (m, a) => [V.inSize(m, a), ...m.hidden.map(h => h.n), m.outputs.length];
  V.layers = (m, a) => { const s = V.sizes(m, a); return s.slice(1).map((o, i) => ({ i, in: s[i], out: o, params: s[i] * o + o, isOut: i === m.hidden.length, act: i < m.hidden.length ? m.hidden[i].act : 'softmax' })); };
  V.params = (m, a) => m.kind === 'mlp' ? V.layers(m, a).reduce((s, l) => s + l.params, 0) : V.varBased(m) ? V.capEq(m, V.inSize(m, a)) : 0;
  V.inText = (m, a) => {
    if (!V.varBased(m)) return 'texte brut';
    const p = [], k = V.ups(a, m.id).length;
    if (m.in.vars.length) p.push(`${m.in.vars.length} variable${m.in.vars.length > 1 ? 's' : ''}`);
    if (k) p.push(`${V.upstreamSize(m, a)} sorties de ${k} modèle${k > 1 ? 's' : ''}`);
    return p.join(' + ') || (a ? '—' : 'dépend de l\'architecture');
  };

  /* ---------- Versions entraînées : une par (modèle, amont) ---------- */
  const h32 = s => { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return (h >>> 0).toString(36); };
  V.structSig = m => JSON.stringify([m.kind, m.in.vars, m.outputs, m.target || 'label', m.hidden, m.base || '', m.tp || null]);
  /* Signature d'un modèle dans une architecture = sa définition + celles de tous ses amonts. Même signature = même modèle entraîné, réutilisable. */
  V.sigOf = (a, id, memo) => { memo = memo || {}; if (memo[id]) return memo[id]; const m = V.model(id); if (!m) return '?'; memo[id] = '~'; return memo[id] = h32(V.structSig(m) + '|' + (V.ups(a, id).length ? (m.stack || 'cv5') : '') + '|' + V.ups(a, id).map(u => V.sigOf(a, u, memo)).join(',')); };
  /* État d'un modèle dans une architecture : {state:'trained'|'todo'|'stale', acc, reused, shared} */
  /* État d'entraînement lu sur l'INSTANCE (H2) : dossier models/<id>/<version>, version = signature de la structure
     du modèle ET de ses amonts (dans l'architecture choisie). */
  V.trained = {};
  V.verOf = (m, a) => 'v' + V.sigOf(a || { ins: {} }, m.id);
  V.stat = (m, a) => {
    const shared = V.archsUsing(m.id).length > 1, rec = V.trained[m.id + '/' + V.verOf(m, a)];
    if (rec) return { state: 'trained', acc: rec.acc, reused: false, shared, own: !V.ups(a, m.id).length, rec };
    const any = Object.keys(V.trained).some(k => k.startsWith(m.id + '/'));
    return { state: any ? 'stale' : 'todo', acc: null, reused: false, shared, own: !V.ups(a, m.id).length };
  };
  V.status = (m, a) => { const s = V.stat(m, a); return s.state === 'trained' ? { t: s.reused ? 'entraîné (réutilisé)' : 'entraîné', c: 'ok' } : s.state === 'stale' ? { t: 'à ré-entraîner', c: 'warn' } : { t: 'à entraîner', c: 'warn' }; };
  /* Les modèles aval se mettent à jour tout seuls (signature) ; cette fonction ne liste que l'impact d'une modification. */
  V.invalidate = () => {};
  V.impact = id => V.archsUsing(id).map(a => ({ arch: a, models: V.archModels(a).filter(m => m.id !== id && V.dependsOn(a, m.id, id) && V.stat(m, a).state === 'trained') })).filter(x => x.models.length);
  V.archSig = a => JSON.stringify([a.stages.map(s => s.models.map(id => { const m = V.model(id); if (!m) return id; const st = V.stat(m, a); return [id, st.state, st.acc, V.inSize(m, a), V.ups(a, id)]; }))]);
  V.archReady = a => { const x = V.archModels(a); return x.length > 0 && x.some(m => m.role === 'final') && x.every(m => V.stat(m, a).state === 'trained'); };



  /* ---------- Types de modèles ---------- */
  V.KINDS = {
    mlp: { label: 'Réseau de neurones (MLP)', short: 'MLP', visual: true, cpu: false, desc: "Réseau de neurones : des couches de neurones se passent des nombres. Il lit les variables calculées, apprend les combinaisons utiles et en tire des probabilités (softmax). Souple et puissant ; demande un peu de réglage (couches, neurones, dropout) et peut apprendre par cœur." },
    cart: { label: 'Arbre de décision (CART)', short: 'Arbre', visual: true, cpu: true, desc: "Arbre de décision : une suite de questions oui/non sur les variables (« la ponctuation dépasse-t-elle tel seuil ? ») qui mène à une réponse. Très lisible, rapide, tourne sur le CPU. Un arbre seul est moins précis qu'un réseau et surapprend vite s'il devient trop profond." },
    forest: { label: 'Forêt aléatoire', short: 'Forêt', visual: false, cpu: true, desc: "Forêt aléatoire : de nombreux arbres, chacun entraîné sur une partie différente des données, qui votent ensemble. Robuste, peu de réglages, difficile à faire surapprendre. Ses probabilités sont souvent un peu timides (à calibrer) et elle est moins lisible qu'un arbre seul." },
    boost: { label: 'Gradient boosting', short: 'Boosting', visual: false, cpu: true, desc: "Gradient boosting : de petits arbres ajoutés un à un, chacun corrigeant les erreurs des précédents. Souvent le plus précis sur des variables calculées ; plus de réglages (profondeur, nombre d'arbres, taux d'apprentissage) et il peut surapprendre si on ajoute trop d'arbres." },
    logreg: { label: 'Régression logistique', short: 'Logistique', visual: false, cpu: true, desc: "Régression logistique : une somme pondérée des variables, transformée en probabilité. Le plus simple et le plus lisible ; sert de référence et de modèle final bien calibré. Il ne voit que les relations « en ligne droite » entre variables." },
    finetune: { label: 'Fine-tuning (texte brut)', short: 'Fine-tuning', visual: true, cpu: false, desc: "Fine-tuning : on reprend un transformer déjà entraîné par d'autres et on le spécialise sur ta tâche. Il lit le texte brut. Le plus puissant sur le style, mais lourd : il a besoin du GPU." }
  };
  V.TP = { cart: { maxDepth: 6, minLeaf: 20 }, forest: { nTrees: 200, maxDepth: 12, minLeaf: 5 }, boost: { nTrees: 300, maxDepth: 5, minLeaf: 20, lr: 0.1 }, logreg: { C: 1 } };
  V.tpOf = m => Object.assign({}, V.TP[m.kind] || {}, m.tp || {});
  V.tpText = (kind, tp) => kind === 'cart' ? `profondeur ${tp.maxDepth} · feuille min. ${tp.minLeaf}` : kind === 'forest' ? `${tp.nTrees} arbres · profondeur ${tp.maxDepth} · feuille min. ${tp.minLeaf}` : kind === 'boost' ? `${tp.nTrees} arbres · profondeur ${tp.maxDepth} · η ${tp.lr}` : kind === 'logreg' ? `régularisation C = ${tp.C}` : '';
  V.leaves = (kind, tp, nTrain) => { const l = Math.min(Math.pow(2, tp.maxDepth || 1), Math.max(2, Math.floor(nTrain / (tp.minLeaf || 1)))); return kind === 'cart' ? l : kind === 'forest' ? l * tp.nTrees : kind === 'boost' ? l * tp.nTrees : 0; };
  /* « paramètres équivalents » : sert à estimer le risque de surapprentissage (voir simCurves) */
  V.capEq = (m, nin) => { const tp = V.tpOf(m), n = V.nTrain(m), k = m.outputs.length; if (m.kind === 'logreg') return Math.max(2000, nin * k); const L = Math.min(Math.pow(2, tp.maxDepth), Math.max(2, n / tp.minLeaf)); return Math.round(m.kind === 'cart' ? L * 40 : m.kind === 'forest' ? L * 40 : tp.nTrees * L * tp.lr * 8); };
  V.steps = m => { const tp = V.tpOf(m); return m.kind === 'cart' ? Math.max(2, tp.maxDepth) : m.kind === 'forest' ? 12 : m.kind === 'boost' ? 20 : 12; };
  V.treeSolutions = (diag, kind, tp, hp) => {
    const s = [], best = diag.best + 1, steps = hp.epochs;
    if (diag.state === 'over') {
      if (kind === 'cart') s.push({ id: 'early', t: `Limiter la profondeur à ${Math.max(2, best)} (meilleur niveau)`, why: "L'arbre s'arrête quand la validation était la meilleure.", op: { tp: { maxDepth: Math.max(2, best) } } });
      else s.push({ id: 'early', t: `Garder ${Math.max(10, Math.round(tp.nTrees * best / steps))} arbres sur ${tp.nTrees}`, why: 'On arrête les ajouts quand la validation était la meilleure.', op: { tp: { nTrees: Math.max(10, Math.round(tp.nTrees * best / steps)) } } });
      s.push({ id: 'minleaf', t: `Exiger plus d'exemples par feuille (${tp.minLeaf} → ${Math.min(200, tp.minLeaf * 3)})`, why: "Une feuille qui s'appuie sur peu de textes apprend du bruit.", op: { tp: { minLeaf: Math.min(200, tp.minLeaf * 3) } } });
      if (tp.maxDepth > 3) s.push({ id: 'depth', t: `Réduire la profondeur (${tp.maxDepth} → ${Math.max(2, tp.maxDepth - 3)})`, why: "Moins de questions successives = moins d'apprentissage par cœur.", op: { tp: { maxDepth: Math.max(2, tp.maxDepth - 3) } } });
      if (kind === 'boost') s.push({ id: 'lr', t: `Diviser le taux d'apprentissage par 2 (${tp.lr} → ${+(tp.lr / 2).toFixed(3)})`, why: 'Chaque arbre corrige moins : le modèle avance plus prudemment.', op: { tp: { lr: +(tp.lr / 2).toFixed(3) } } });
      if (kind === 'cart') s.push({ id: 'forest', t: 'Passer à une forêt aléatoire', why: 'Moyenner beaucoup d\'arbres réduit fortement le surapprentissage (à faire dans « Modifier sa structure »).', op: null });
      if (hp.nTrain < 100000) s.push({ id: 'data', t: `Annoter plus de textes (${V.fr(hp.nTrain)} exemples d'entraînement seulement)`, why: 'Plus d\'exemples = meilleur remède, mais plus long (page 2).', op: null });
    } else if (diag.state === 'under') {
      if (kind === 'logreg') { s.push({ id: 'tree', t: 'Passer à un arbre ou à un boosting', why: 'Une régression logistique ne capte pas les interactions entre variables.', op: null }); s.push({ id: 'C', t: `Réduire la régularisation (C ${tp.C} → ${tp.C * 5})`, why: 'Laisse les poids grandir davantage.', op: { tp: { C: tp.C * 5 } } }); }
      else { s.push({ id: 'depth', t: `Augmenter la profondeur (${tp.maxDepth} → ${tp.maxDepth + 2})`, why: "L'arbre est trop simple pour la tâche.", op: { tp: { maxDepth: tp.maxDepth + 2 } } }); if (kind !== 'cart') s.push({ id: 'trees', t: `Ajouter des arbres (${tp.nTrees} → ${tp.nTrees * 2})`, why: 'Plus d\'arbres = plus de capacité.', op: { tp: { nTrees: tp.nTrees * 2 } } }); s.push({ id: 'minleaf', t: `Autoriser des feuilles plus petites (${tp.minLeaf} → ${Math.max(2, Math.round(tp.minLeaf / 2))})`, why: 'Permet des découpages plus fins.', op: { tp: { minLeaf: Math.max(2, Math.round(tp.minLeaf / 2)) } } }); }
    }
    return s;
  };

  /* ---------- Machine (profil modifiable) et plan d'exécution d'un LLM ---------- */
  V.hw = () => (V.conn && V.conn.hw) || { gpu: 'Quadro RTX 5000', vram: 16, ram: 28, vcpu: 4, disk: 400, bw: 448, rambw: 31 };
  V.fast = () => { try { return localStorage.getItem('dst.fast') === '1'; } catch (e) { return false; } };
  Object.defineProperty(V, 'GPU', { get: () => V.hw().vram });
  V.PRECL = { 2: '16 bits', 1: '8 bits', 0.5: '4 bits' };
  /* mode : 'gpu' (tient dans la VRAM) · 'mixte' (GPU + RAM, plus lent) · 'cpu' (RAM seule, très lent) · 'no' */
  V.llmPlan = (m, precSel) => {
    const hw = V.hw(), ramFree = Math.max(0, hw.ram - 5), precs = precSel === 'auto' || precSel == null ? [2, 1, 0.5] : [+precSel];
    let pl = null;
    for (const p of precs) { const need = m.total * p * 1.2; if (need <= hw.vram - 2) { pl = { prec: p, mode: 'gpu', vram: need, ram: 0 }; break; } }
    if (!pl) {
      const p = precs[precs.length - 1], need = m.total * p * 1.2, g = Math.max(0, hw.vram - 2);
      pl = need <= ramFree ? { prec: p, mode: 'cpu', vram: 0, ram: need } : (need <= g + ramFree && g > 4) ? { prec: p, mode: 'mixte', vram: g, ram: need - g } : { prec: p, mode: 'no', vram: need, ram: 0 };
    }
    const act = m.active * pl.prec;   // Go lus à chaque jeton
    if (pl.mode === 'gpu') pl.tps = Math.min(60000, 20000 / m.active) * (hw.bw / 300) * (pl.prec <= 0.5 ? 1.4 : pl.prec <= 1 ? 1.2 : 1) * Math.max(0.35, Math.min(1, (hw.vram - pl.vram) / 6));
    else if (pl.mode === 'cpu') pl.tps = 0.85 * hw.rambw / act;
    else if (pl.mode === 'mixte') { const f = pl.vram / (pl.vram + pl.ram); pl.tps = 0.85 / (act * (f / hw.bw + (1 - f) / hw.rambw)); }
    else pl.tps = 0;
    pl.disk = m.total * pl.prec * 1.05;
    return pl;
  };
  V.MODE_LAB = { gpu: ['dans le GPU', 'ok'], mixte: ['GPU + RAM (plus lent)', 'warn'], cpu: ['CPU seul (très lent)', 'warn'], no: ['ne tient pas', 'bad'] };
  /* Installation : modèles requis = générateurs (page 3) + annotateurs (page 2) ; téléchargés = conn.dl */
  V.annotIds = () => Object.values((V.gen && V.gen.annot) || {}).filter(Boolean);
  V.required = () => [...new Set([...Object.keys((V.gen && V.gen.models) || {}), ...V.annotIds()])];
  V.modelsSync = () => { const req = V.required(), dl = V.conn.dl || [], missing = req.filter(x => !dl.includes(x)), extra = dl.filter(x => !req.includes(x)); return { req, dl, missing, extra, ok: !missing.length && !extra.length }; };
  V.diskUse = () => { const hw = V.hw(); const mods = (V.conn.dl || []).map(id => V.llm(id)).filter(Boolean).reduce((s, m) => s + V.llmPlan(m, (V.gen && V.gen.prec) || 'auto').disk, 0); const dat = Object.values(V.pipe || {}).reduce((t, l) => t + Object.values(l).reduce((u, x) => u + ((x && x.bytes) || 0), 0), 0) / 1e9; return { models: mods, data: dat, total: mods + dat, disk: hw.disk }; };
  V.NEED_LAB = { ollama: 'Ollama installé', gpu: 'carte graphique détectée', env: 'environnement installé', hf: 'jeton Hugging Face', models: 'modèles à jour (téléchargés)' };

  /* ---------- Générateurs : mesures estimées ---------- */
  V.llm = id => LLMS.find(m => m.id === id);
  V.llmVram = (m, prec) => m.total * prec * 1.2;                      // Go : suit le TOTAL des paramètres
  V.llmTps = (m, prec) => V.llmPlan(m, prec).tps;   // jetons/s (lot, GPU 24 Go)
  V.TOK_PER_WORD = 1.5;                                               // ordre de grandeur pour le français
  V.tokPerText = (words, promptFactor) => Math.round((words || V.LEN.mean) * V.TOK_PER_WORD * (promptFactor || 1));
  V.llmTpm = (m, prec, words, promptFactor) => V.llmTps(m, prec) * 60 / V.tokPerText(words, promptFactor);   // textes / minute
  /* Indice de qualité rédactionnelle 1–10 : ÉDITORIAL (pas une mesure). 1 ≈ quelques millions de paramètres, 10 ≈ modèles de pointe du grand public. */
  V.llmQuality = m => { const p = m.moe ? Math.sqrt(m.total * m.active) : m.total; const q = 1 + 9 * (Math.log10(p * 1e9) - 6.7) / (12.3 - 6.7) + (m.gen || 0); return Math.max(1, Math.min(9.5, Math.round(q * 10) / 10)); };
  /* Réglages d'échantillonnage conseillés (à confirmer dans les docs officielles au moment du script) */
  V.llmSampling = (m, free) => {
    if (m.fam === 'gemma') return { temp: 1.0, top_p: .95, top_k: 64 };
    const base = m.fam === 'qwen' ? { temp: free ? .9 : .7, top_p: free ? .95 : .8, top_k: 20 } : { temp: free ? .9 : .7, top_p: .95, top_k: 50 };
    if (m.total < 2) base.temp = Math.min(base.temp, .8);
    return base;
  };

  /* ---------- Entraînement : diagnostic et solutions (règles appliquées aux courbes RÉELLES) ---------- */
  V.nTrain = m => ((V.colInfo.texts || {}).train) || 0;
  /* Règles de diagnostic (reprises telles quelles par le futur programme) */
  V.diagnose = (c, hp) => {
    const EP = c.EP, last = EP - 1, best = c.va.indexOf(Math.max(...c.va)), gap = c.tr[last] - c.va[last];
    if (EP < 3) return { state: 'ok', evidence: [`Écart entraînement − validation : ${(gap * 100).toFixed(1)} points`, 'Trop peu de points de courbe pour juger plus finement'], best, gap };
    const vlMin = Math.min(...c.vl), vlRise = c.vl[last] - vlMin;
    const d = []; for (let i = 1; i < EP; i++) d.push(c.vl[i] - c.vl[i - 1]);
    const jit = Math.sqrt(d.reduce((a, x) => a + x * x, 0) / d.length);
    const ev = [];
    if (jit > .08 && hp.lr > .03) return { state: 'unstable', evidence: [`La perte fait des sauts (écart typique ${jit.toFixed(2)})`, `Taux d'apprentissage élevé : ${hp.lr}`], best, gap };
    if ((gap > .04 && vlRise > .02) || gap > .08 || (vlRise > .06 && best < EP - 3)) {
      ev.push(`Écart entraînement − validation : ${(gap * 100).toFixed(1)} points`); if (vlRise > .02) ev.push(`La perte de validation remonte depuis l'époque ${best + 1} (+${vlRise.toFixed(2)})`); if (best < EP - 1) ev.push(`Meilleure époque : ${best + 1} sur ${EP}`);
      return { state: 'over', evidence: ev, best, gap, strong: gap > .08 };
    }
    if (c.va[last] < .86 && gap < .03) return { state: 'under', evidence: [`Précision de validation basse (${(c.va[last] * 100).toFixed(1)} %) et écart faible (${(gap * 100).toFixed(1)} pt) : le modèle n'apprend pas assez`, hp.hidden.length === 0 ? 'Aucune couche cachée' : `${hp.params.toLocaleString('fr-FR')} paramètres seulement`], best, gap };
    return { state: 'ok', evidence: [`Écart entraînement − validation : ${(gap * 100).toFixed(1)} points`, `Meilleure époque : ${best + 1} sur ${EP}`], best, gap };
  };
  V.DIAG = { ok: ['Apprentissage sain', 'ok'], over: ['Surapprentissage', 'bad'], under: ['Sous-apprentissage', 'warn'], unstable: ['Entraînement instable', 'bad'] };
  /* Solutions classées par efficacité estimée. Chaque op décrit une modification à appliquer : {hp:{...}} (réglages) ou {shrink:x} / {dropFamily:id} (structure). */
  V.solutions = (diag, hp, m) => {
    const s = [];
    if (diag.state === 'over') {
      s.push({ id: 'early', t: `Réentraîner en s'arrêtant à la meilleure époque (${diag.best + 1})`, why: "Le modèle enregistré est celui de la dernière époque : s'arrêter plus tôt évite d'apprendre par cœur (et raccourcit le calcul).", op: { hp: { epochs: diag.best + 1 } } });
      if (hp.dropout < .3) s.push({ id: 'drop', t: `Augmenter le dropout (${String(hp.dropout).replace('.', ',')} → ${String(Math.min(.5, +(hp.dropout + .2).toFixed(1))).replace('.', ',')})`, why: 'Éteint au hasard une partie des neurones : le réseau ne peut plus tout mémoriser.', op: { hp: { dropout: Math.min(.5, +(hp.dropout + .2).toFixed(1)) } } });
      if (m && m.hidden.length && m.hidden.some(h => h.n > 16)) s.push({ id: 'shrink', t: 'Réduire de moitié le nombre de neurones', why: 'Moins de paramètres = moins de capacité à apprendre le bruit.', op: { shrink: .5 } });
      const fam = m && m.in.vars.length && new Set(m.in.vars.map(V.famOf)).size > 1 ? ['ngram', 'ton', 'ponct', 'stats'].find(f => m.in.vars.some(v => V.famOf(v) === f)) : null;
      if (fam) s.push({ id: 'noisy', t: `Retirer la famille « ${(FAM.find(f => f.id === fam) || {}).label} » des entrées`, why: 'Les familles très nombreuses ajoutent du bruit sur peu d\'exemples.', op: { dropFamily: fam } });
      s.push({ id: 'l2', t: 'Ajouter une régularisation L2 (0,001)', why: 'Pénalise les poids trop grands.', op: { hp: { l2: .001 } } });
      if (hp.nTrain < 100000) s.push({ id: 'data', t: `Annoter plus de textes (${V.fr(hp.nTrain)} exemples d'entraînement seulement)`, why: 'Plus d\'exemples = meilleur remède, mais plus long (page 2).', op: null });
    } else if (diag.state === 'under') {
      s.push({ id: 'grow', t: 'Ajouter des neurones ou une couche cachée', why: 'Le réseau est trop petit pour la tâche.', op: { grow: 2 } });
      s.push({ id: 'ep', t: `Entraîner plus longtemps (${hp.epochs} → ${hp.epochs * 2} époques)`, why: 'La courbe monte encore : laisse-lui le temps.', op: { hp: { epochs: hp.epochs * 2 } } });
      if (hp.dropout > 0) s.push({ id: 'nodrop', t: 'Réduire le dropout à 0', why: 'Inutile de régulariser un modèle qui n\'apprend pas assez.', op: { hp: { dropout: 0 } } });
      s.push({ id: 'lr', t: 'Augmenter le taux d\'apprentissage (×3)', why: 'Si l\'apprentissage est lent, des pas plus grands aident.', op: { hp: { lr: +(hp.lr * 3).toFixed(4) } } });
    } else if (diag.state === 'unstable') {
      s.push({ id: 'lr', t: `Diviser le taux d'apprentissage par 10 (${hp.lr} → ${+(hp.lr / 10).toFixed(5)})`, why: 'Des pas trop grands font « sauter » la perte.', op: { hp: { lr: +(hp.lr / 10).toFixed(5) } } });
      s.push({ id: 'batch', t: 'Doubler la taille de lot', why: 'Des lots plus gros lissent le signal.', op: { hp: { batch: hp.batch * 2 } } });
    }
    return s;
  };
  /* Famille d'une colonne réelle (D45) */
  V.famOf = v => (FAM.find(f => f.cols.includes(v)) || {}).id;
  /* Courbes écrites par creerModeles.py → format attendu par diagnose ({EP, tr, va, tl, vl}) */
  V.realCurves = cv => { const l = (cv || []).filter(p => p && p.val_acc != null); return { EP: l.length, steps: l.map(p => p.step), tr: l.map(p => p.train_acc), va: l.map(p => p.val_acc), tl: l.map(p => p.train_loss), vl: l.map(p => p.val_loss) }; };
  /* Fiche envoyée aux scripts d'entraînement (creerModeles.py) pour un modèle dans une architecture (ou seul si a est vide) */
  V.isTr = k => k === 'cart' || k === 'forest' || k === 'boost' || k === 'logreg';
  V.buildSpec = (m, a) => {
    const hp = Object.assign({ epochs: 12, lr: 0.003, batch: 32, dropout: 0.1, l2: 0 }, m.hp || {});
    const ups = V.ups(a, m.id).map(id => ({ id, version: V.verOf(V.model(id), a) }));
    return { id: m.id || '(nouveau)', name: m.name, kind: m.kind, vars: m.in.vars.slice(), target: m.target || 'label', outputs: m.outputs.slice(), ups,
      tp: V.isTr(m.kind) ? V.tpOf(m) : undefined, hidden: m.kind === 'mlp' ? m.hidden.map(h => ({ n: h.n, act: h.act })) : [], hp,
      opt: Object.assign({ on: false, score: 'accuracy', trials: 20 }, m.opt || {}), stack: m.stack || 'cv5', seed: 42, version: m.id ? V.verOf(m, a) : 'base' };
  };
  V.rebest = id => { const l = V.runs[id] || []; const b = l.find(r => r.manual) || l.reduce((x, y) => !x || y.vaAcc > x.vaAcc ? y : x, null); l.forEach(r => r.best = r === b); };
  V.addRun = (modelId, run) => { V.runs[modelId] = V.runs[modelId] || []; V.runs[modelId].unshift(run); V.rebest(modelId); V.save(); };

  V.models = rd(KM, () => []); V.archs = rd(KA, () => []); V.tests = rd(KT, () => ({}));
  V.axes = rd(KX, AXES_SEED); V.pipe = rd(KP, blankPipe); V.conn = rd(KC, blankConn); V.gen = rd(KG, GEN_SEED);
  V.runs = rd(KR, () => ({}));
  /* Réparation de l'état gardé dans le navigateur : un ancien état ou un état incomplet ne doit jamais bloquer les pages. */
  (() => {
    const obj = x => x && typeof x === 'object' && !Array.isArray(x);
    if (!Array.isArray(V.models)) V.models = []; if (!Array.isArray(V.archs)) V.archs = [];
    if (!obj(V.tests)) V.tests = {}; if (!obj(V.runs)) V.runs = {};
    if (!Array.isArray(V.axes) || !V.axes.every(a => a && a.id && Array.isArray(a.classes))) V.axes = AXES_SEED();
    if (!obj(V.gen)) V.gen = GEN_SEED(); V.gen = Object.assign(GEN_SEED(), V.gen);
    if (!obj(V.conn)) V.conn = blankConn(); const bc = blankConn();
    V.conn = Object.assign({}, bc, V.conn); V.conn.setup = Object.assign({}, bc.setup, obj(V.conn.setup) ? V.conn.setup : {});
    if (!Array.isArray(V.conn.dl)) V.conn.dl = []; V.conn.on = false;      // l'état réel est relu sur le serveur (syncConn)
    const bp = blankPipe(); if (!obj(V.pipe)) V.pipe = bp;
    LANGS.forEach(l => { const o = obj(V.pipe[l[0]]) ? V.pipe[l[0]] : {}; V.pipe[l[0]] = {}; ['human', 'annot', 'ia', 'clean'].forEach(k => V.pipe[l[0]][k] = Object.assign({}, bp[l[0]][k], obj(o[k]) ? o[k] : {})); });
  })();
  Object.keys(V.runs).forEach(id => V.rebest(id));
  window.DST = V;
})();
