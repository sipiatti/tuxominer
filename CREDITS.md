# Credits / Forrásmegjelölés

Author / Szerző: **Siposs Attila** <sipiatti@gmail.com>. The game, its artwork and audio were created using vibe coding, with the help of Grok Bot. / A játék (a grafikával és hangokkal együtt) vibe coding technikával, a Grok Bot segítségével készült.

| Asset | Files | Source | License |
|---|---|---|---|
| Penguin miner sprites (normal / happy with pickaxe / sad / dizzy / crown, with a lamp helmet) | `tuxominer/assets/penguins/*.png`, `tuxominer/assets/svg/miner*.svg` | Original artwork, `tools/make_assets.py` (Tux-*inspired*, not derived from Larry Ewing's Tux files) | **CC0 1.0** |
| Mine tiles: hidden, floor, start gallery, rock, mine, crater, flag, exit, weight, digbot, lantern | `tuxominer/assets/tiles/*.png`, `tuxominer/assets/svg/tile_*.svg` | Original artwork, `tools/make_assets.py` | **CC0 1.0** |
| UI icons (heart, clock, pickaxe, infinity, trophy, home, globe, gear, music, speaker, pause, restart, …) and the app icon | `tuxominer/assets/icons/*.png`, `data/icons/*` | Original artwork, `tools/make_assets.py` | **CC0 1.0** |
| Sound effects: click, hover, step, reveal, flag, unflag, boom, denied, drop, smash, dig, bot_go, hint, hint_gain, tick, level, victory, defeat | `tuxominer/assets/sounds/*.wav` | Original, synthesized from code (numpy) in `tools/make_sounds.py` | **CC0 1.0** |
| Music: "Bányászpingvin" (menu loop, 112 BPM, G major) and "Jégbánya" (gameplay loop, 88 BPM, A minor) | `tuxominer/assets/music/menu.ogg`, `game.ogg` | Original compositions, synthesized by `tools/make_sounds.py` (ffmpeg/libvorbis used only as the encoder) | **CC0 1.0** |
| Font **Baloo 2** (500, 700, 800) | `tuxominer/assets/fonts/Baloo2-*.ttf` | Copyright 2019 The Baloo 2 Project Authors, https://github.com/EkType/Baloo2 | **SIL Open Font License 1.1**, `tuxominer/assets/fonts/OFL.txt` |
| Game engine | not bundled | pygame, https://www.pygame.org | LGPL 2.1 |

**Game idea:** TuxoMiner is a remake of the author's own earlier pygame game *Mine Escape*, reworked with new rules, tools, artwork, sound and music. Minesweeper-style numbers are a common game mechanic; no third-party artwork, sounds or music are included.

"Tux" the Linux penguin was originally drawn by Larry Ewing using The GIMP. TuxoMiner's penguins are independent drawings in a similar spirit.
