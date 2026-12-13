EHM PIXEL FACES
===============
Pixel-art faces for every player in Eastside Hockey Manager, made from YOUR save,
so it works with any roster, database or era, and with the new players (newgens)
your save creates every season.

- A player always gets the same face (it comes from his name and birth date).
- It never replaces a picture you already have, so real-photo face packs win;
  pixel faces only fill in players who have no picture.

SETUP (once)
1. In EHM: Preferences > turn OFF "Save Compressed". Save your game.
2. In Steam: right-click Eastside Hockey Manager > Properties > General >
   Launch Options, and paste (with the real path to this folder):
     "C:\path\to\EHM Pixel Faces\EHM Faces Launcher.bat" %command%
   For a Workshop subscription the folder is
     ...\Steam\steamapps\workshop\content\301120\<item number>
3. Press Play.

WHAT HAPPENS WHEN YOU PRESS PLAY
Your newest uncompressed save is read and every player without a picture gets a
face in <EHM install>\data\pictures\players, then the game starts. The first run
on a new save draws thousands of faces, so it keeps going in the background while
you play (a few minutes); after that each launch takes a few seconds. If anything goes wrong, the faces are skipped and the game starts anyway.
New players get their faces the next time you save, quit and press Play.

NEEDS
Python 3 (python.org or Anaconda). The launcher installs Pillow and numpy by
itself the first time you press Play.
