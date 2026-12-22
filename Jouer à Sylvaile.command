#!/bin/zsh
# Double-clic pour jouer : installe si besoin, construit, puis ouvre le jeu dans le navigateur.
cd "$(dirname "$0")" || exit 1
command -v npm >/dev/null || source ~/.zshrc 2>/dev/null
command -v npm >/dev/null || { echo "Node.js est requis : https://nodejs.org"; read -r; exit 1; }
[ -d node_modules ] || npm install || exit 1
[ -d dist ] || npm run build || exit 1
echo "Sylvaile est lancé. Ferme cette fenêtre pour arrêter le jeu."
npx vite preview --port 5189 --open
