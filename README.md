![Menu d'accueil de Sylvaile : un papillon monarque posé sur une échinacée](docs/cover.jpg)

# Sylvaile

**Un petit jeu 3D contemplatif : tu es un papillon dans une vieille forêt endormie.**

Vole librement, pose-toi où tu veux, et réveille douze grandes fleurs pour ramener la lumière. L'une d'elles attend dans la cabane du garde forestier. Pas de chronomètre, pas d'ennemi : juste la forêt.

![Vol au-dessus de la clairière](docs/vol.jpg)

![L'intérieur de la cabane du garde forestier](docs/cabane.jpg)

## Le jeu

- **Huit papillons** au choix : Monarque, Grand Sylvain, Échiquier, Paon-du-jour, Machaon, Morpho bleu, Citron, Apollon
- **Douze fleurs à réveiller**, de quatre espèces : échinacée, coquelicot, tournesol et nénuphar
- **Une cabane à visiter**, avec son feu de cheminée
- **Atterrissage libre** sur les arbres, rochers, plantes, lanternes et au sol, puis marche à leur surface
- **Une météo changeante** : éclaircie, brume, pluie, orage et neige
- **De quoi s'orienter** : colonnes de lumière, traînée de pollen, boussole et carte
- **Une forêt qui se réveille** : chaque fleur ouverte rend ses couleurs à la zone qui l'entoure
- **Ambiance générée en direct** : rayons de soleil, brume, vent, cascade, musique et chants d'oiseaux

## Jouer

Il faut [Node.js](https://nodejs.org) 22 ou plus récent, un ordinateur avec clavier et souris, et un navigateur récent.

**Sur Mac**, double-clique sur `Jouer à Sylvaile.command`. Le premier lancement installe et construit le jeu.

**Sur tous les systèmes :**

```bash
git clone https://github.com/CamiloBrvo/Sylvaile.git
cd Sylvaile
npm install
npm run build
npm run preview
```

Ouvre ensuite http://localhost:5189.

## Commandes

| Touche | Action |
|---|---|
| Souris | Orienter le vol |
| `Z` / `W` / `↑` | Avancer |
| `S` / `↓` | Faire demi-tour |
| `Q` / `A` / `←` et `D` / `→` | Se pencher |
| `Espace` et `Ctrl` / `C` | Monter et descendre |
| `Maj` | Accélérer |
| `E` ou clic | Se poser, s'envoler |
| `F` | Suivre le parfum de la fleur la plus proche |
| `Tab` | Ouvrir la carte |
| `M` | Changer la météo |
| `Échap` | Pause |

## Performances

La qualité s'adapte seule à l'ordinateur et baisse si le jeu ralentit. Quatre niveaux (minimale, basse, moyenne, haute) se choisissent aussi dans les réglages. Il faut un navigateur avec WebGL 2.

## Sous le capot

Le jeu tourne dans le navigateur avec [Three.js](https://threejs.org) et des shaders GLSL. Tous les modèles, textures et sons sont originaux : les modèles sont générés par des scripts Python dans Blender, et le son par le navigateur.

| Dossier | Contenu |
|---|---|
| `blender/` | Scripts de modélisation et fichiers `.blend` |
| `public/` | Modèles, textures et niveau exportés |
| `src/world/` | Forêt, matériaux, vent, eau et rendu |
| `src/game/` | Vol, atterrissage, caméra et animation |
| `src/ui/`, `src/audio/` | Menus et son |
| `tools/` | Tests, captures et mesure des performances |

### Développement

| Commande | Effet |
|---|---|
| `npm run dev` | Serveur de développement sur http://localhost:5188 |
| `npm run assets` | Régénère les modèles (Blender 5.3 requis) |
| `npm run check` | Vérifie les modèles exportés |
| `npm test` | Joue une partie complète automatiquement (serveur de développement lancé, Chrome requis) |
| `npm run test:weather` | Vérifie toutes les météos |
| `npm run test:corners` | Coince le papillon dans les angles et vérifie que rien ne traverse les murs |
