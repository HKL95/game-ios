#ifndef MMX_EXTERNAL_DISPLAY_H_
#define MMX_EXTERNAL_DISPLAY_H_

#include <stdbool.h>
#include <stdint.h>

// Moves the game full screen onto a TV or monitor when one is connected (USB-C or AirPlay), and back when it goes.
// The phone then shows the touch controls only.
void ExternalDisplay_install(void* uiWindow);

// While the game is on the external display, gives its drawable size in pixels and returns true.
bool ExternalDisplay_drawableSize(int32_t* outW, int32_t* outH);

#endif
