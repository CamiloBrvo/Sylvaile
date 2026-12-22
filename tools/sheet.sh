#!/bin/sh
# contact sheet from 6 shots: tools/sheet.sh a b c d e f
cd "$(dirname "$0")/../docs/shots" && ffmpeg -v error -y -i $1.jpg -i $2.jpg -i $3.jpg -i $4.jpg -i $5.jpg -i $6.jpg -filter_complex "[0]scale=960:-1[a];[1]scale=960:-1[b];[2]scale=960:-1[c];[3]scale=960:-1[d];[4]scale=960:-1[e];[5]scale=960:-1[f];[a][b]hstack[x];[c][d]hstack[y];[e][f]hstack[z];[x][y][z]vstack=3" sheet.jpg
