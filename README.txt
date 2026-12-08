FFXI Controller Bridge
======================

Lets you play FFXI over Steam Link (Steam Remote Play) with a controller.

Steam can't hook into FFXI, so Steam Link's controller never reaches the game.
This app is something Steam CAN hook into. It reads the controller Steam gives
it and copies it onto a virtual Xbox 360 controller (ViGEmBus driver) that FFXI
sees like a normal plugged-in controller.


ONE-TIME SETUP
--------------
1. Add the bridge to Steam
   Steam > Games > Add a Non-Steam Game to My Library > Browse, and pick:
       C:\Program Files\FFXI Controller Bridge\ffxi_bridge.exe
   If the file picker gives an error, add any program instead, then open its
   Properties and paste the path above into "Target".

2. Set its controller options
   Right-click "ffxi_bridge" in your library > Properties > Controller:
     - Set Steam Input to "Enable Steam Input"
     - Controller Layout: choose the "Gamepad" template

3. Make sure FFXI uses XInput
   - Windower / retail: FFXI Config tool > Gamepad > enable XInput.
   - Ashita v4: in your boot profile, the last value of padmode000 must be 1,
     e.g.  padmode000 = 1,1,0,0,1,1
     (Ashita ignores the FFXI Config tool, so set it in the profile.)

4. If FFXI runs as administrator, Steam must too
   Otherwise Windows blocks Steam's input from reaching it (even taps/clicks).
   Exit Steam fully, then right-click Steam > Run as administrator.


EACH TIME YOU PLAY
------------------
1. Connect with Steam Link from your phone/device.
2. Launch "ffxi_bridge" from your Steam library.
3. Check the bridge window:
     - "Steam hook: yes" and "Bridge: ON"
     - The sticks/buttons in the input view move when you use your controller
4. Start FFXI however you normally do. Leave the bridge running.


TROUBLESHOOTING
---------------
Steam hook says "no"
  Launch the bridge from Steam (not from the Start menu or desktop).

Input view doesn't move
  Try selecting a different Input slot (1-4) instead of Auto.
  Click the bridge window once to focus it and see if input appears.

Input moves, but FFXI doesn't respond
  Unplug other controllers from the PC so the virtual controller is first.
  Re-check step 3 (XInput) above.

Doubled or "ghost" inputs
  Steam is grabbing the virtual controller. Steam > Settings > Controller:
  turn off "Enable Steam Input for Xbox controllers".

Wrong buttons in game
  Your FFXI button map was set up for DirectInput. Remap it with XInput on.

Settings and error logs are stored in:
  %APPDATA%\FFXIControllerBridge


CREDITS
-------
ViGEmBus (c) Nefarius Software Solutions - BSD-3-Clause
vgamepad - MIT License
pygame-ce - LGPL
