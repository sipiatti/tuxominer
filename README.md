# TuxoMiner 🐧⛏️

*[English below](#english)*

Vidám, pingvines **aknamező-kaland** Python 3 + pygame alapon: a régi *Mine Escape* modern, Tuxo-stílusú feldolgozása.
A Tuxo játékcsalád tagja a [Tuxdoku](https://github.com/sipiatti/tuxdoku), a [TuxoMage](https://github.com/sipiatti/tuxomage), a [TuxoFlood](https://github.com/sipiatti/tuxoflood) és a TuxBone mellett.

> **Szerző:** Siposs Attila <sipiatti@gmail.com>  
> A játék *vibe coding* technikával, a **Grok Bot** segítségével készült.

![Játék közben](screenshots/02_gameplay.png)

## A játék

Tux, a bányászpingvin az **alsó tárnából** (a világoskék sorból) indul, és a felső sorban lévő, **zöld nyilas kijáratig** kell eljutnia egy 16 × 12-es aknamezőn.

* Minden mező, amelyre Tux rálép, **felfedődik**, és megmutatja, **hány akna van a nyolc szomszédjában** (mint az aknakeresőben).
* Ha Tux **0-s mezőn** áll, a nyolc szomszédja is felfedődik. **Láncreakció nincs**, tehát a bánya felfedezése a te dolgod.
* A **sziklák** (a 3. szinttől) járhatatlanok, de látszanak.
* Aknára lépve Tux **megszédül, és egy életet veszít**. Az akna helyén kráter marad, amelyen nem lehet átmenni, Tux pedig az utolsó biztonságos mezőn folytatja.
* **Az első lépés mindig biztonságos:** a kezdőhely feletti 3 × 2-es zseb aknamentes, és a kijárathoz mindig vezet aknamentes út.
* **Fair pályák:** a generátor olyan pályát választ, amely a megnyitásból **tisztán logikával** végigjárható (a kipróbált mintákban 95–100%). Ha ritkán mégsem talál ilyet, az eszközök (lámpa, súly, ásórobot) segítenek tovább.

### Módok és nehézség

| | Könnyű | Nehéz |
|---|---|---|
| Életek | **3** | **1** |
| Idő | csak pontot ad (gyors szint = időbónusz) | **visszaszámlálás** szintenként (90 + 8·szint mp); ha lejár, az is egy élet |
| Lámpa (tipp), maximum | **3** | **1** |
| Aknák | 20 → 44 | 26 → 50 |

* **Expedíció:** 8 egyre mélyebb tárna, a 8. után győzelem. **Végtelen bánya:** addig mész lefelé, amíg bírod.
* Az óra az **első lépéssel** indul.

### Eszközök

| Eszköz | Billentyű | Mit csinál |
|---|---|---|
| **Zászló** | F + nyíl, vagy jobb klikk | megjelöl egy gyanús mezőt; zászlós mezőre Tux nem lép rá véletlenül. **Levehető** (újra F + nyíl vagy jobb klikk). Korlátlan, a bal panel mutatja a hátralévő aknák számát. |
| **Súly** | D, célzás nyilakkal/egérrel, Enter / kattintás | egy **3 × 3-as** területet tör össze Tuxtól 2–3 mezőre (a kezdősorra nem). Minden aknát és sziklát megsemmisít, és felfedi a területet. Az **előnézet** zölden vagy pirosan jelzi, oda lehet-e ejteni. |
| **Ásórobot** | B + irány (nyíl vagy kattintás) | **bármelyik irányba** egyenes alagutat ás a faltól vagy szikláig, és útközben mindent felfed. Az első aknát hatástalanítja, és ott megáll. |
| **Lámpa** | H | felfed egy **biztonságos** mezőt a bejárt rész mellett (a kikövetkeztethetőket és a kijárat felé esőket részesíti előnyben). **Minden 30 felfedett mező** után visszatöltődik egy, a maximumig. |

Szintenkénti készlet: könnyűn 1–3 súly és a 2. szinttől 1–3 ásórobot, nehezen kevesebb. A megmaradt eszközök bónuszpontot érnek.

### Pontozás

+2 pont minden felfedett mezőért, +5 minden hatástalanított aknáért, szintenként: **50 × szint**, **időbónusz** (könnyű: 2 pont a bónuszidő alatt maradt másodpercenként, nehéz: 3 pont minden hátralévő másodpercért), **15 pont** minden megmaradt eszközért, **5 pont** minden helyes zászlóért, és **50 pont** a hibátlan (élet vesztése nélküli) szintért.

### Irányítás

| Egér / billentyű | Hatás |
|---|---|
| Nyilak / kattintás a szomszéd mezőre | lépés |
| Kattintás egy távolabbi mezőre | Tux odasétál a bejárt mezőkön át |
| Jobb klikk | zászló fel/le |
| F, D, B, H | zászló, súly, ásórobot, lámpa (a jobb oldali gombokkal is) |
| Esc | eszköz-mód megszakítása, illetve szünet |
| P | szünet (folytatás, új játék, beállítások, súgó, mentés és menü) |
| M / S, F11 | zene / hangok be-ki, teljes képernyő |

* **IBus / magyar billentyűzet:** a betűparancsok (F, D, B, H, P, M, S) akkor is működnek, ha a beviteli módszer a billentyűkódot elnyeli (a játék kikapcsolja a szövegbevitelt, és a karakterre, végső esetben a fizikai billentyűre figyel). A név beírásakor a szövegbevitel bekapcsol, így az ékezetes betűk is mennek.
* A félbehagyott játék **mentődik**, és a főmenüben a **Folytatás** gombbal folytatható. Új játék indításakor a mentett játék befejezettnek számít, a pontszáma pedig felkerülhet a ranglistára.
* **Rekordok:** helyi top 10 módonként és nehézségenként (névvel), plusz statisztika (játszott, nyert, legmélyebb szint).
* Mentés helye: `~/.local/share/tuxominer/progress.json` (vagy `$XDG_DATA_HOME/tuxominer`, illetve `$TUXOMINER_DATA_DIR`).

## Futtatás

```bash
sudo apt install python3-pygame      # vagy: pip install -r requirements.txt
python3 -m tuxominer                 # a projekt mappájából
python3 -m tuxominer --lang en --fullscreen --mute
```

Tesztek: `python3 -m unittest` (nincs szükség pytestre). Bot-szimulációk: `python3 tools/simulate.py 40 --diff hard`.

### Debian/Ubuntu csomag (.deb)

```bash
packaging/build_deb.sh                           # -> dist/tuxominer_0.1.0_all.deb
sudo apt install ./dist/tuxominer_0.1.0_all.deb  # telepítés
tuxominer                                        # vagy a menüből: Játékok → TuxoMiner
sudo apt remove tuxominer                        # eltávolítás
```

---

## English

A cheerful penguin **minefield adventure** in Python 3 with pygame 2: a modern, Tuxo-style remake of the old *Mine Escape*.
It belongs to the Tuxo family next to [Tuxdoku](https://github.com/sipiatti/tuxdoku), [TuxoMage](https://github.com/sipiatti/tuxomage), [TuxoFlood](https://github.com/sipiatti/tuxoflood) and TuxBone.

> **Author:** Siposs Attila <sipiatti@gmail.com>  
> This game was created using *vibe coding*, with the help of **Grok Bot**.

**Goal.** Tux the miner starts in the **bottom gallery** and must reach the **exit with the green arrow** on the top row of a 16 × 12 minefield.
Every tile Tux steps on is revealed and shows how many mines touch it (all eight neighbours). When Tux stands on a **0**, its eight neighbours are revealed too. There is **no chain reaction**, so exploring is up to you.
Rocks (from level 3) block the way. Stepping on a mine makes Tux dizzy and **costs a life**; the crater blocks that tile and Tux carries on from the last safe one.
**The first step is always safe** (a 3 × 2 pocket above the start is mine-free, and a mine-free path to the exit always exists), and the generator picks boards that can be **solved by pure logic** from the opening (95–100% in the sampled runs). On the rare exceptions the tools help you through.

**Modes and difficulty.** *Expedition*: 8 ever deeper levels, then victory. *Endless*: keep going down and chase records.
Easy: **3 lives**, time only adds a bonus, up to **3 lanterns**, 20 → 44 mines. Hard: **1 life**, a **countdown** per level (90 + 8·level s; running out costs a life), up to **1 lantern**, 26 → 50 mines. The clock starts with your first move.

**Tools.**
* **Flag** (F + arrow, or right click): mark a suspected mine so Tux never steps on it by accident. Flags are **removable** and unlimited; the left panel shows the mines left.
* **Weight** (D, aim with the arrows or the mouse, Enter / click to drop): crushes a **3 × 3** area 2–3 tiles from Tux (never the start row), destroying every mine and rock inside and revealing it. The **preview** turns green or red.
* **Digbot** (B + a direction): digs a straight tunnel in **any direction** up to a wall or rock, revealing it. It defuses the first mine and stops there.
* **Lantern** (H): reveals a **safe** tile next to the explored area (preferring deducible tiles and tiles towards the exit). One comes back after every **30 revealed tiles**, up to the maximum.

**Scoring.** +2 per revealed tile and +5 per defused mine. Per level: 50 × level, a time bonus (Easy: 2 per second under the bonus time; Hard: 3 per second left), 15 per tool left, 5 per correct flag, and 50 for a flawless level.

**Controls.** Arrows or a click on a neighbour to move · click a distant tile to walk there over explored tiles · right click to flag · **F D B H** tools (or the buttons on the right) · **Esc** cancels a tool or pauses · **P** pause · **M / S** music / sounds · **F11** fullscreen.
Letter commands also work under IBus and other input methods that swallow the key code: text input is switched off, and the game reads the character, or the physical key as a last resort. It is switched back on only while you type your name.
An unfinished game is saved and resumed with **Continue**. Local top-10 records per mode and difficulty, plus statistics. Save file: `~/.local/share/tuxominer/progress.json` (or `$XDG_DATA_HOME/tuxominer`, or `$TUXOMINER_DATA_DIR`).

**Run:** `python3 -m tuxominer [--lang hu|en] [--fullscreen] [--mute]` (needs `python3-pygame` or `pip install -r requirements.txt`). Tests: `python3 -m unittest`. Bot simulations: `python3 tools/simulate.py`.

**Debian package:** `packaging/build_deb.sh` builds a reproducible `dist/tuxominer_0.1.0_all.deb` with plain `dpkg-deb`.
Install it with `sudo apt install ./dist/tuxominer_0.1.0_all.deb`. It depends on `python3 (>= 3.10)` and `python3-pygame (>= 2.1)`.

**Project layout**

```
tuxominer/             game package (python3 -m tuxominer)
  engine.py              rules: board generator with fairness check, moves, tools, hints, scoring (pure Python)
  keyinput.py            IBus-proof letter keys
  i18n.py                Hungarian / English strings
  storage.py             settings / statistics / high scores / saved game JSON
  audio.py               sound effects + music (silent fallback)
  app.py, ui.py, theme.py, resources.py   pygame front end
  assets/                fonts (OFL), penguins, tiles, icons, sounds, music (CC0)
tools/make_assets.py     regenerates all artwork from SVG code
tools/make_sounds.py     synthesizes all sound effects + music
tools/simulate.py        headless auto-player simulations
tools/screenshots.py     headless screenshots
data/                    desktop entry + icons
packaging/               build_deb.sh, launcher, man page, debian/
tests/                   unittest suite (engine, fairness, saves, keys, i18n, audio, headless UI, simulations)
```

License: MIT © 2026 Siposs Attila (code); assets see [CREDITS.md](CREDITS.md).
