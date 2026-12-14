"""One-time Spotify play-button calibration.

Opens Spotify to a search, then records WHERE you click to play. That exact spot
is saved so Shweta can auto-click it for every future "gaana bajao".
"""
import sys, os, time, ctypes, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # loads .env
import pyautogui
from assistant.skills import spotify as sp

print("Opening Spotify search...", flush=True)
sp._ensure_spotify_open()
time.sleep(1.0)
os.startfile("spotify:search:" + urllib.parse.quote("tum hi ho arijit singh"))
time.sleep(4.5)
print("\n>>> Spotify pe us PLAY BUTTON par apna MOUSE le jaao aur HILAO MAT. <<<", flush=True)
print(">>> (Click nahi karna — bas mouse wahan rakho. 15 sec baad position save hogi.) <<<\n", flush=True)

for i in range(15, 0, -1):
    print("%2d sec..." % i, flush=True)
    time.sleep(1)
captured = pyautogui.position()

if captured:
    W, H = pyautogui.size()
    fx, fy = captured[0] / W, captured[1] / H
    sp.save_play_calibration(fx, fy)
    print("CALIB_OK fx=%.4f fy=%.4f (screen %dx%d, click %d,%d)" % (fx, fy, W, H, captured[0], captured[1]), flush=True)
else:
    print("CALIB_FAIL: koi click capture nahi hua", flush=True)
