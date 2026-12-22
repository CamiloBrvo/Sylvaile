![Menu d'accueil de Sylvaile : un papillon monarque posé sur une échinacée](docs/cover.jpg)

# Sylvaile

**Un petit jeu 3D contemplatif : tu es un papillon dans une vieille forêt endormie.**

Vole librement, pose-toi sur les troncs, les rochers et les souches, et réveille huit échinacées pour ramener la lumière. Pas de chronomètre, pas d'ennemi : juste la forêt.

![Vol au-dessus de la clairière](docs/vol.jpg)

## Le jeu

- **Trois papillons** au choix : Monarque, Grand Sylvain, Échiquier
- **Atterrissage libre** sur les arbres, rochers, souches, lanternes et au sol, puis marche à leur surface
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
| `S` / `↓` | Freiner |
| `Q` / `A` / `←` et `D` / `→` | Se pencher |
| `Espace` et `Ctrl` / `C` | Monter et descendre |
| `Maj` | Accélérer |
| `E` ou clic | Se poser, s'envoler |
| `Échap` | Pause |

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
