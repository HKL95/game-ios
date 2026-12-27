#ifndef MMX_LAUNCHER_H
#define MMX_LAUNCHER_H

// Loads env.txt from the folder (writing the default one first if there is none) into iosControls, shows the settings
// screen unless LAUNCHER=0, and returns when the player presses Play.
void Launcher_run(const char* folder);

#endif
