[h1]EHM Pixel Faces[/h1]
Pixel-art faces for every player in your Eastside Hockey Manager save, including all the newgens your save creates every season. Faces are made from your own save, so it works with any roster, database or era.

[list]
[*]Every player gets his own face, and always the same one.
[*]Real-photo face packs are never touched: pixel faces only fill in players with no picture.
[*]New players get faces automatically when you start the game. No exporting, no Editor.
[/list]

[h2]Setup (do these in order, once)[/h2]
[olist]
[*][b]Install Python.[/b] If you already have Anaconda, skip this step. Otherwise install Python 3 from python.org and tick [i]"Add python.exe to PATH"[/i] during setup. Then open Command Prompt and run:
[code]pip install pillow numpy[/code]
[*][b]Subscribe[/b] to this item and let Steam download it.
[*][b]Turn off compressed saves.[/b] In EHM go to Preferences, untick [i]Save Compressed[/i], then load your career and save it once. The mod can only read uncompressed saves.
[*][b]Find the mod folder.[/b] It's in your Steam library at:
[code]Steam\steamapps\workshop\content\301120\<this item's number>[/code]
The item number is the number at the end of this page's web address.
[*][b]Set the launch option.[/b] In Steam, right-click Eastside Hockey Manager > Properties > General > Launch Options and paste this, with your folder path from step 4:
[code]"C:\Program Files (x86)\Steam\steamapps\workshop\content\301120\ITEMNUMBER\EHM Faces Launcher.bat" %command%[/code]
[*][b]Press Play.[/b] A small window says "Updating EHM faces...", then the game opens.
[/olist]

[h2]What to expect[/h2]
[list]
[*][b]First launch on a save:[/b] thousands of faces get drawn. This carries on in the background for a few minutes while you play, and faces appear as they're made.
[*][b]Every launch after that:[/b] only new players get faces, which takes a few seconds.
[*][b]New players during a season:[/b] they get faces the next time you save, quit and press Play.
[*]The mod always reads your [b]most recently saved uncompressed[/b] game.
[*]If anything goes wrong, the faces step is skipped and the game starts normally.
[/list]

[h2]Troubleshooting[/h2]
[list]
[*][b]No window appears when you press Play:[/b] check the launch option. The quotes around the path and the [i]%command%[/i] at the end are both needed.
[*][b]The window says "No uncompressed save found":[/b] repeat step 3.
[*][b]The window closes with a Python error:[/b] repeat step 1 and make sure Pillow and numpy installed.
[*][b]Faces not showing in-game:[/b] check that pictures are appearing in [i]Eastside Hockey Manager\data\pictures\players[/i].
[/list]

[h2]Removing it[/h2]
Clear the launch option and unsubscribe. The faces already made stay in [i]data\pictures\players[/i]. Delete them from there if you want them gone.
