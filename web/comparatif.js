/* Tableaux « quand utiliser quel modèle » : affichés quand aucun modèle n'est ouvert.
   La colonne de la méthode de la page est en gras. */
(() => {
  const L = ['À utiliser quand', 'Points forts', 'Limites', 'Lisibilité', 'Vitesse', 'Réglages à connaître'];
  const CLASSIF = {
    titre: 'Quelle méthode de classification choisir ?',
    cols: {
      logreg: ['Régression logistique', ['Tu veux une base simple et un modèle expliquable, ou peu de lignes.', 'Rapide, stable, coefficients interprétables (odds ratios).', 'Frontières droites seulement : ne voit pas les interactions sans qu\'on les ajoute.', 'Très bonne', 'Très rapide', 'C (régularisation) : petit = modèle plus simple.']],
      cart: ['Arbre de décision (CART)', ['Tu dois expliquer la décision avec des règles « si... alors ».', 'Se lit comme un schéma, gère les non-linéarités sans préparation.', 'Instable : un petit changement des données change l\'arbre ; surapprend vite.', 'Très bonne', 'Rapide', 'Profondeur maximale, lignes minimum par feuille.']],
      rf: ['Forêt aléatoire', ['Tu veux un bon score sans beaucoup de réglages, sur des données variées.', 'Robuste, peu sensible aux valeurs extrêmes, donne l\'importance des variables.', 'Plus lente et moins lisible qu\'un arbre ; gros modèle.', 'Moyenne', 'Moyenne', 'Nombre d\'arbres, profondeur.']],
      boost: ['Boosting', ['Tu cherches le meilleur score possible sur des données en tableau.', 'Souvent le plus précis en classification classique.', 'Sensible au surapprentissage et au bruit ; plus de réglages.', 'Faible', 'Moyenne', 'Nombre d\'étapes, vitesse d\'apprentissage, profondeur.']],
      nb: ['Naive Bayes', ['Tu as peu de données, ou tu veux une référence très rapide.', 'Fonctionne avec très peu de lignes, instantané.', 'Suppose les variables indépendantes : rarement vrai ; probabilités souvent mal calibrées.', 'Bonne', 'Instantanée', 'Lissage.']],
      knn: ['KNN (plus proches voisins)', ['Tu veux une méthode intuitive : « il ressemble à ses voisins ».', 'Aucun entraînement, s\'adapte à des formes irrégulières.', 'Lent pour prédire sur de gros jeux ; sensible aux variables inutiles et à l\'échelle.', 'Bonne', 'Lente à la prédiction', 'Nombre de voisins k.']],
      svm: ['SVM', ['Tu as beaucoup de variables et des classes séparables, ou une frontière courbe (noyau radial).', 'Efficace en grande dimension, frontière à marge maximale.', 'Lent sur de très gros jeux ; réglages C et gamma à ajuster ; peu lisible.', 'Moyenne (linéaire) à faible (radial)', 'Moyenne à lente', 'C, noyau (droite ou courbe), gamma.']],
      mlp: ['Réseau de neurones (MLP)', ['Tu as beaucoup de lignes et des relations complexes.', 'Très flexible, capte des motifs compliqués.', 'Gourmand en données et en réglages ; boîte noire.', 'Faible', 'Lente', 'Couches, neurones, vitesse d\'apprentissage, arrêt précoce.']],
    },
  };
  const REGR = {
    titre: 'Quelle méthode de régression choisir ?',
    cols: {
      lineaire: ['Régression linéaire', ['Tu veux une équation simple, interprétable, comme point de départ.', 'Coefficients lisibles, tests statistiques (p-values) et diagnostics.', 'Instable si les variables sont très corrélées ; ne voit que les liens linéaires.', 'Très bonne', 'Instantanée', 'Aucun.']],
      ridge: ['Ridge', ['Tes variables sont corrélées entre elles ou nombreuses.', 'Stabilise les coefficients, garde toutes les variables.', 'Ne retire aucune variable ; coefficients un peu biaisés.', 'Très bonne', 'Instantanée', 'α (choisi par validation croisée).']],
      lasso: ['Lasso', ['Tu veux aussi savoir quelles variables comptent vraiment.', 'Met à zéro les variables inutiles : sélection automatique.', 'Parmi des variables corrélées, en garde une un peu au hasard.', 'Très bonne', 'Rapide', 'α (choisi par validation croisée).']],
      mlp: ['Réseau de neurones (MLP)', ['Tu as beaucoup de lignes et un lien non linéaire.', 'Capte des courbes et des interactions complexes.', 'Gourmand en données ; pas de formule lisible ; plus de réglages.', 'Faible', 'Lente', 'Couches, neurones, vitesse d\'apprentissage, passages maximum.']],
    },
  };
  const GROUPES = {
    titre: 'Quelle méthode de groupes choisir ?',
    cols: {
      kmeans: ['K-means', ['Tu as beaucoup de lignes et tu veux des groupes compacts, de taille comparable.', 'Rapide, même sur des milliers de lignes ; propose le nombre de groupes par la silhouette.', 'Suppose des groupes ronds ; le résultat dépend un peu du point de départ.', 'Bonne : un profil moyen par groupe', 'Rapide', 'Le nombre de groupes']],
      cah: ['CAH', ['Tu veux voir comment les lignes se regroupent pas à pas, ou tu as peu de lignes.', 'Dendrogramme : on voit toutes les fusions et on choisit où couper ; pas de hasard.', 'Compare toutes les lignes deux à deux : lente et limitée sur de gros jeux.', 'Très bonne : l\'arbre des fusions', 'Lente', 'Le type de lien et le nombre de groupes']]
    },
  };
  function dessiner(el, famille, kind) {
    const T = famille === 'regression' ? REGR : famille === 'groupes' ? GROUPES : CLASSIF, ids = Object.keys(T.cols);
    const cell = (id, v) => id === kind ? `<td style="background:var(--orange-pale)"><b>${v}</b></td>` : `<td>${v}</td>`;
    el.innerHTML = `<div class="card"><h2 style="margin:0 0 4px">${T.titre}</h2><p class="muted small">Il n'y a pas de meilleure méthode dans l'absolu : compare-en deux ou trois sur les mêmes données. La colonne en gras est celle de cette page.</p>
      <div class="scroll"><table class="tbl"><tr><th></th>${ids.map(id => id === kind ? `<th style="background:var(--orange-pale)"><b>${T.cols[id][0]}</b></th>` : `<th>${T.cols[id][0]}</th>`).join('')}</tr>
      ${L.map((l, i) => `<tr><th style="white-space:nowrap">${l}</th>${ids.map(id => cell(id, T.cols[id][1][i])).join('')}</tr>`).join('')}</table></div></div>`;
  }
  window.COMPARATIF = { dessiner };
})();
