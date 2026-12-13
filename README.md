# EHM Pixel Faces

Pixel-art faces for every player in your **Eastside Hockey Manager** save, including all the newgens your save creates every season. Faces are made from your own save, so it works with any roster, database or era.

![EHM Pixel Faces in game](docs/ingame.jpg)

- Every player gets his own face, and always the same one.
- Other face packs always win: players with a picture in a subscribed Workshop face pack (or already in your players folder) are skipped, and if a pack adds a player later, his pixel face is removed so the real picture shows.
- New players get faces automatically when you start the game. No exporting, no Editor.

<details>
<summary>More sample faces</summary>

![Sample faces](docs/preview.png)

</details>

## Setup

Do these in order, once.

1. **Install Python 3.** If you already have Python or Anaconda, skip this step. Otherwise install it from [python.org](https://www.python.org/downloads/) and tick *"Add python.exe to PATH"* during setup. The launcher installs the two libraries it needs (Pillow and numpy) by itself the first time you press Play.

2. **Turn off compressed saves.** In EHM go to Preferences, untick *Save Compressed*, then load your career and save it once. The mod can only read uncompressed saves.

3. **Get the mod.** Subscribe on the Steam Workshop, or download this repo (**Code → Download ZIP**).

4. **Install it.**
   - **Workshop:** open the item's folder (`Steam\steamapps\workshop\content\301120\<item number>`) and double-click **Install.bat**. It copies the mod into `Eastside Hockey Manager\data\pictures\EHM Pixel Faces` and puts the launch-option line on your clipboard. Don't run the mod from the Workshop folder itself: Steam can replace that folder at any time.
   - **ZIP:** unzip it into `Eastside Hockey Manager\data\pictures\EHM Pixel Faces`.

5. **Set the launch option.** In Steam, right-click Eastside Hockey Manager → **Properties → General → Launch Options** and paste (Install.bat already copied it for you):

   ```
   "C:\Program Files (x86)\Steam\steamapps\common\Eastside Hockey Manager\data\pictures\EHM Pixel Faces\EHM Faces Launcher.bat" %command%
   ```

6. **Press Play.** A small window says *"Updating EHM faces..."*, then the game opens.

## What to expect

- **First launch on a save:** thousands of faces get drawn. This carries on in the background for a few minutes while you play, and faces appear as they're made.
- **Every launch after that:** only new players get faces, which takes a few seconds.
- **New players during a season:** they get faces the next time you save, quit and press Play.
- The mod always reads your **most recently saved uncompressed** game.
- If anything goes wrong, the faces step is skipped and the game starts normally.
- Workshop updates to this mod are copied into your installed copy automatically when you press Play.

Faces are 157×200 PNGs saved in `<EHM install>\data\pictures\players`, named `First_Last_d_m_yyyy.png` (EHM's face-pack naming).

## Troubleshooting

| Problem | Fix |
|---|---|
| No window appears when you press Play | Check the launch option. The quotes around the path and the `%command%` at the end are both needed. |
| The window says "No uncompressed save found" | Repeat step 2. |
| "Python 3 was not found" | Repeat step 1, then restart Steam so it sees the new install. |
| The window closes with a Python error | Open Command Prompt and run `pip install pillow numpy`. |
| Faces not showing in-game | Check that pictures are appearing in `Eastside Hockey Manager\data\pictures\players`. |

## Removing it

1. Clear the launch option and unsubscribe.
2. Delete `data\pictures\EHM Pixel Faces`.
3. Delete the files listed in `data\pictures\ehm_pixel_faces_made.txt` from `data\pictures\players`. That list holds every face the mod made, and only those.

## Files

| File | Purpose |
|---|---|
| `Install.bat` | One-time install from the Workshop copy into the game's own folder |
| `EHM Faces Launcher.bat` | Steam launch-option wrapper: updates faces, then starts EHM |
| `ehm_save_faces.py` | Reads the save, finds players, draws missing faces |
| `facecore.py` | The pixel face generator |
| `face_parts.json` | Palettes, hairstyles and face part data |

Run `python ehm_save_faces.py --help` for options (`--save`, `--out`, `--wild 0/1/2`, `--list`).

How the save is read is documented in [docs/SAVE_FORMAT.md](docs/SAVE_FORMAT.md).

## Credits

Face art from the Hockey Nation Manager face generator. Not affiliated with Sports Interactive or Steam.
