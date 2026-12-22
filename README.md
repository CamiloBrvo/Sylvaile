![Menu d'accueil de Sylvaile : un papillon monarque posé sur une échinacée](docs/cover.jpg)

# Sylvaile

**Un petit jeu 3D contemplatif : tu es un papillon dans une vieille forêt endormie.**

Vole librement, pose-toi où tu veux, et réveille douze grandes fleurs pour ramener la lumière. L'une d'elles attend dans la cabane du garde forestier. Pas de chronomètre ni de fin de partie brutale : au pire, un geai te bouscule un peu.

[![Extraits de la bande-annonce de Sylvaile](docs/trailer.gif)](docs/trailer.mp4)

**[Voir la bande-annonce avec le son (30 s)](docs/trailer.mp4)**

| | |
|---|---|
| ![Une biche, un lapin et un morpho bleu dans la clairière](docs/biche.jpg) | ![Un renard assis sur le sentier regarde passer un machaon](docs/renard.jpg) |
| ![Un geai fond sur le papillon](docs/geai.jpg) | ![Un monarque sous l'orage](docs/orage.jpg) |
| ![La carte de la forêt](docs/carte.jpg) | ![L'intérieur de la cabane du garde forestier](docs/cabane.jpg) |

## Le jeu

- **Huit papillons** au choix : Monarque, Grand Sylvain, Échiquier, Paon-du-jour, Machaon, Morpho bleu, Citron, Apollon
- **Douze fleurs à réveiller**, de quatre espèces : échinacée, coquelicot, tournesol et nénuphar. Elles changent de place à chaque partie
- **Des animaux** qui vivent leur vie : biches, renards et lapins, qui s'enfuient si tu fonces sur eux
- **Des geais** à éviter : ils crient, puis attaquent seulement si tu restes trop près. Pose-toi ou accélère pour leur échapper
- **Une cabane à visiter**, avec son feu de cheminée
- **Atterrissage libre** sur les arbres, rochers, plantes, lanternes et au sol, puis marche à leur surface
- **Une météo changeante** : éclaircie, brume, pluie, orage et neige
- **De quoi s'orienter** : colonnes de lumière, traînée de pollen, et une carte à la souris (zoom, déplacement, clic pour se faire guider)
- **Une forêt qui se réveille** : chaque fleur ouverte rend ses couleurs à la zone qui l'entoure
- **Un secret** : la vieille stèle gravée attend qu'un papillon s'y pose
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
| `Tab` | Ouvrir la carte, à explorer à la souris |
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
| `src/world/` | Forêt, matériaux, fourrure, vent, eau et rendu |
| `src/game/` | Vol, atterrissage, caméra, animaux et animation |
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
| `npm run test:secret` | Vérifie le secret de la forêt, de bout en bout |
| `npm run test:leaks` | Vérifie qu'on ne peut pas sortir du décor autour de la cascade |
