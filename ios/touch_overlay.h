#ifndef _BS_IOS_TOUCH_OVERLAY_H_
#define _BS_IOS_TOUCH_OVERLAY_H_

#include <stdbool.h>

// `button` is the runner's gamepad slot index (0 = A ... 15 = D-pad right)
typedef void (*TouchOverlayButtonCallback)(int button, bool down);

// Installs the on-screen controller on top of the given UIWindow. Callbacks run on the main thread.
void TouchOverlay_install(void* uiWindow, TouchOverlayButtonCallback onButton);

// Hides the overlay (releasing held buttons) while a physical controller is connected.
void TouchOverlay_setVisible(bool visible);

// Moves the overlay into another view (the phone's screen while the game is on an external display).
void TouchOverlay_attach(void* uiView);

void TouchOverlay_showMessage(const char* message);

#endif
