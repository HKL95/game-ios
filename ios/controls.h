// Control settings from env.txt, and how controller and touch input become the game's one gamepad.
// Plain C so it can be tested without iOS.
#ifndef MMX_CONTROLS_H
#define MMX_CONTROLS_H

#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

// Gamepad slot indices used by runner_gamepad.c
#define CONTROLS_BUTTONS 17
enum { BUTTON_A, BUTTON_B, BUTTON_X, BUTTON_Y, BUTTON_LB, BUTTON_RB, BUTTON_LT, BUTTON_RT, BUTTON_SELECT, BUTTON_START,
       BUTTON_L3, BUTTON_R3, BUTTON_UP, BUTTON_DOWN, BUTTON_LEFT, BUTTON_RIGHT, BUTTON_HOME };

static const char* const CONTROLS_NAMES[CONTROLS_BUTTONS] = {
    "A", "B", "X", "Y", "LB", "RB", "LT", "RT", "SELECT", "START", "L3", "R3", "UP", "DOWN", "LEFT", "RIGHT", "HOME"
};

enum { TOUCH_AUTO, TOUCH_ALWAYS, TOUCH_OFF };
enum { STICK_DPAD, STICK_ANALOG, STICK_OFF };

typedef struct {
    int map[CONTROLS_BUTTONS]; // what the game receives for each button, -1 for nothing
    int key[CONTROLS_BUTTONS]; // with keyboard on, the GameMaker key code each received button presses, 0 for none
    int touchMode, leftStick;
    bool rightStick, haptics, floatingPad, launcher, externalDisplay, keyboard;
    float touchSize, touchOpacity, deadzone;
} ControlsConfig;

extern ControlsConfig iosControls;

static const char* const CONTROLS_DEFAULT_ENV =
    "# Settings. One KEY=VALUE per line, lines starting with # are ignored.\n"
    "# Changes made here apply the next time the game starts.\n"
    "\n"
    "# Show the settings screen when the game starts: 1 or 0\n"
    "LAUNCHER=1\n"
    "\n"
    "# On a TV or monitor: 1 = the game fills it and the phone holds the buttons, 0 = mirror the phone\n"
    "EXTERNAL_DISPLAY=1\n"
    "\n"
    "# On-screen buttons: auto (hidden while a controller is connected), always, off\n"
    "TOUCH_CONTROLS=auto\n"
    "# 0.7 to 1.2\n"
    "TOUCH_SIZE=1.0\n"
    "# 0.3 (faint) to 2.5 (strong)\n"
    "TOUCH_OPACITY=1.0\n"
    "TOUCH_HAPTICS=1\n"
    "# floating (follows your thumb) or fixed\n"
    "DPAD=floating\n"
    "\n"
    "# Controller left stick: dpad (works as the D-pad), analog, off\n"
    "LEFT_STICK=dpad\n"
    "# How far a stick must move before it counts, 0.1 to 0.8. Raise it if a worn stick drifts.\n"
    "STICK_DEADZONE=0.35\n"
    "RIGHT_STICK=1\n"
    "\n"
    "# Button mapping: MAP_<button you press>=<button the game receives>\n"
    "# A B X Y LB RB LT RT SELECT START L3 R3 UP DOWN LEFT RIGHT HOME NONE\n"
    "MAP_A=A\nMAP_B=B\nMAP_X=X\nMAP_Y=Y\nMAP_LB=LB\nMAP_RB=RB\nMAP_LT=LT\nMAP_RT=RT\n"
    "MAP_SELECT=SELECT\nMAP_START=START\n"
    "\n"
    "# How buttons reach the game: gamepad, or keyboard for a game without controller support\n"
    "INPUT=gamepad\n"
    "# With INPUT=keyboard, the key each button presses: a letter or digit, UP DOWN LEFT RIGHT ENTER SPACE SHIFT\n"
    "# CONTROL ALT ESCAPE TAB BACKSPACE F1 to F12, or NONE\n"
    "KEY_UP=UP\nKEY_DOWN=DOWN\nKEY_LEFT=LEFT\nKEY_RIGHT=RIGHT\n"
    "KEY_A=Z\nKEY_B=X\nKEY_X=C\nKEY_Y=V\nKEY_LB=A\nKEY_RB=S\nKEY_LT=Q\nKEY_RT=W\n"
    "KEY_START=ENTER\nKEY_SELECT=ESCAPE\n";

static const struct { const char* name; int code; } CONTROLS_KEYS[] = {
    {"UP", 38}, {"DOWN", 40}, {"LEFT", 37}, {"RIGHT", 39}, {"ENTER", 13}, {"SPACE", 32}, {"SHIFT", 16},
    {"CONTROL", 17}, {"ALT", 18}, {"ESCAPE", 27}, {"TAB", 9}, {"BACKSPACE", 8}
};
#define CONTROLS_KEY_NAMES (sizeof(CONTROLS_KEYS) / sizeof(CONTROLS_KEYS[0]))

// The key code for a name as written in env.txt: 0 for NONE, -1 if it is not a key
static inline int Controls_keyNamed(const char* name) {
    if (!strcasecmp(name, "NONE")) return 0;
    if (name[0] != '\0' && name[1] == '\0') {
        int c = name[0] >= 'a' && name[0] <= 'z' ? name[0] - 'a' + 'A' : name[0];
        return (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ? c : -1;
    }
    if (name[0] == 'F' || name[0] == 'f') {
        char* end = NULL;
        long number = strtol(name + 1, &end, 10);
        if (end != name + 1 && *end == '\0' && number >= 1 && number <= 12) return 111 + (int)number;
    }
    for (size_t i = 0; i < CONTROLS_KEY_NAMES; i++)
        if (!strcasecmp(name, CONTROLS_KEYS[i].name)) return CONTROLS_KEYS[i].code;
    return !strcasecmp(name, "CTRL") ? 17 : !strcasecmp(name, "ESC") ? 27 : -1;
}

static inline void Controls_defaults(ControlsConfig* c) {
    for (int i = 0; i < CONTROLS_BUTTONS; i++) c->map[i] = i;
    c->touchMode = TOUCH_AUTO;
    c->leftStick = STICK_DPAD;
    c->rightStick = c->haptics = c->floatingPad = c->launcher = c->externalDisplay = true;
    c->touchSize = c->touchOpacity = 1.0f;
    c->deadzone = 0.35f;
    c->keyboard = false;
    static const char* const keys[CONTROLS_BUTTONS] = { "Z", "X", "C", "V", "A", "S", "Q", "W", "ESCAPE", "ENTER",
                                                        "NONE", "NONE", "UP", "DOWN", "LEFT", "RIGHT", "NONE" };
    for (int i = 0; i < CONTROLS_BUTTONS; i++) c->key[i] = Controls_keyNamed(keys[i]);
}

static inline int Controls_buttonNamed(const char* name) {
    for (int i = 0; i < CONTROLS_BUTTONS; i++)
        if (strcasecmp(name, CONTROLS_NAMES[i]) == 0) return i;
    return -1;
}

static inline float controlsNumber(const char* value, float low, float high, float fallback) {
    char* end = NULL;
    float number = strtof(value, &end);
    if (end == value || number != number) return fallback;
    return number < low ? low : number > high ? high : number;
}

static inline bool controlsFlag(const char* value, bool fallback) {
    if (!strcmp(value, "1") || !strcasecmp(value, "yes") || !strcasecmp(value, "on") || !strcasecmp(value, "true")) return true;
    if (!strcmp(value, "0") || !strcasecmp(value, "no") || !strcasecmp(value, "off") || !strcasecmp(value, "false")) return false;
    return fallback;
}

static inline void controlsSet(ControlsConfig* c, const char* key, const char* value) {
    if (!strcasecmp(key, "LAUNCHER")) c->launcher = controlsFlag(value, c->launcher);
    else if (!strcasecmp(key, "EXTERNAL_DISPLAY")) c->externalDisplay = controlsFlag(value, c->externalDisplay);
    else if (!strcasecmp(key, "TOUCH_CONTROLS"))
        c->touchMode = !strcasecmp(value, "always") ? TOUCH_ALWAYS : !strcasecmp(value, "off") ? TOUCH_OFF : TOUCH_AUTO;
    else if (!strcasecmp(key, "TOUCH_SIZE")) c->touchSize = controlsNumber(value, 0.7f, 1.2f, c->touchSize);
    else if (!strcasecmp(key, "TOUCH_OPACITY")) c->touchOpacity = controlsNumber(value, 0.3f, 2.5f, c->touchOpacity);
    else if (!strcasecmp(key, "TOUCH_HAPTICS")) c->haptics = controlsFlag(value, c->haptics);
    else if (!strcasecmp(key, "DPAD")) c->floatingPad = strcasecmp(value, "fixed") != 0;
    else if (!strcasecmp(key, "LEFT_STICK"))
        c->leftStick = !strcasecmp(value, "analog") ? STICK_ANALOG : !strcasecmp(value, "off") ? STICK_OFF : STICK_DPAD;
    else if (!strcasecmp(key, "STICK_DEADZONE")) c->deadzone = controlsNumber(value, 0.1f, 0.8f, c->deadzone);
    else if (!strcasecmp(key, "RIGHT_STICK")) c->rightStick = controlsFlag(value, c->rightStick);
    else if (!strcasecmp(key, "INPUT")) c->keyboard = !strcasecmp(value, "keyboard");
    else if (!strncasecmp(key, "KEY_", 4)) {
        int button = Controls_buttonNamed(key + 4), code = Controls_keyNamed(value);
        if (button >= 0 && code >= 0) c->key[button] = code;
    }
    else if (!strncasecmp(key, "MAP_", 4)) {
        int from = Controls_buttonNamed(key + 4), to = Controls_buttonNamed(value);
        if (from >= 0 && (to >= 0 || !strcasecmp(value, "NONE"))) c->map[from] = to;
    }
}

// Copies [start, end) into out without surrounding blanks
static inline void controlsTrim(const char* start, const char* end, char* out, size_t size) {
    while (start < end && (*start == ' ' || *start == '\t' || *start == '\r')) start++;
    while (end > start && (end[-1] == ' ' || end[-1] == '\t' || end[-1] == '\r')) end--;
    size_t length = (size_t)(end - start);
    if (length >= size) length = size - 1;
    memcpy(out, start, length);
    out[length] = '\0';
}

// True if the line is an active KEY=VALUE, filling key and value
static inline bool controlsLine(const char* line, const char* end, char* key, char* value, size_t size) {
    const char* equals = memchr(line, '=', (size_t)(end - line));
    if (equals == NULL) return false;
    controlsTrim(line, equals, key, size);
    controlsTrim(equals + 1, end, value, size);
    return key[0] != '\0' && key[0] != '#';
}

// Settings not in the text keep their defaults. As in NX2Apple, the first line for a key wins.
static inline void Controls_parse(ControlsConfig* c, const char* text) {
    Controls_defaults(c);
    if (text == NULL) return;
    // Applying the lines last to first leaves the first one in charge
    size_t length = strlen(text);
    const char* end = text + length;
    while (end > text) {
        const char* line = end;
        while (line > text && line[-1] != '\n') line--;
        char key[64], value[64];
        if (controlsLine(line, end, key, value, sizeof(key))) controlsSet(c, key, value);
        end = line > text ? line - 1 : text;
    }
}

static inline char* Controls_setValue(const char* text, const char* key, const char* value);

// The env.txt written on first launch: the built-in one, with the values chosen for this game when the app was
// made (gamedefaults.env, may be NULL). The caller frees it.
static inline char* Controls_defaultEnv(const char* gameDefaults) {
    char* text = strdup(CONTROLS_DEFAULT_ENV);
    if (gameDefaults == NULL) return text;
    // Last line first, so the first line for a key is the one that stays
    size_t length = strlen(gameDefaults);
    const char* end = gameDefaults + length;
    while (text != NULL && end > gameDefaults) {
        const char* line = end;
        while (line > gameDefaults && line[-1] != '\n') line--;
        char key[64], value[64];
        if (controlsLine(line, end, key, value, sizeof(key))) {
            char* next = Controls_setValue(text, key, value);
            free(text);
            text = next;
        }
        end = line > gameDefaults ? line - 1 : gameDefaults;
    }
    return text;
}

// Returns a new copy of the text with KEY=value: the first line for the key is rewritten, later ones are commented out,
// and everything else is left as it was. The caller frees it.
static inline char* Controls_setValue(const char* text, const char* key, const char* value) {
    if (text == NULL) text = "";
    size_t length = strlen(text), lines = 1;
    for (size_t i = 0; i < length; i++) lines += text[i] == '\n';
    char* out = malloc(length + lines * 2 + strlen(key) + strlen(value) + 8);
    if (out == NULL) return NULL;
    char* to = out;
    bool written = false;
    for (const char* line = text; *line != '\0';) {
        const char* newline = strchr(line, '\n');
        const char* end = newline ? newline : line + strlen(line);
        bool carriage = end > line && end[-1] == '\r';
        char found[64], old[64];
        bool match = controlsLine(line, end, found, old, sizeof(found)) && strcasecmp(found, key) == 0;
        if (match && !written) {
            to = stpcpy(stpcpy(stpcpy(to, key), "="), value);
            if (carriage) *to++ = '\r';
            written = true;
        } else {
            if (match) to = stpcpy(to, "# ");
            memcpy(to, line, (size_t)(end - line));
            to += end - line;
        }
        if (newline) *to++ = '\n';
        line = newline ? newline + 1 : end;
    }
    if (!written) {
        if (to > out && to[-1] != '\n') *to++ = '\n';
        to = stpcpy(stpcpy(stpcpy(stpcpy(to, key), "="), value), "\n");
    }
    *to = '\0';
    return out;
}

// Which directions the left stick is holding, remembered between frames
typedef struct { bool held[4]; } ControlsStick; // up, down, left, right

static inline float controlsDeadzone(float value, float deadzone) {
    return value > -deadzone && value < deadzone ? 0.0f : value;
}

// Turns everything currently held (all controllers and the touch buttons together) into what the game sees.
// axes are left x, left y, right x, right y, and are changed in place.
static inline void Controls_apply(const ControlsConfig* c, const bool* held, float* axes, ControlsStick* stick,
                                  bool* out) {
    bool source[CONTROLS_BUTTONS];
    memcpy(source, held, sizeof(source));
    if (c->leftStick == STICK_DPAD || c->keyboard) { // a keyboard has no analog stick
        float x = axes[0], y = axes[1], absX = x < 0 ? -x : x, absY = y < 0 ? -y : y;
        float toward[4] = { -y, y, -x, x };
        for (int i = 0; i < 4; i++) {
            // A held direction lets go a little lower than it engages, so a resting thumb can't rattle it
            bool on = toward[i] > (stick->held[i] ? c->deadzone * 0.75f : c->deadzone);
            // Up and down need to be clearly meant, or running aims and crouches by accident
            if (i < 2 && absY < absX * 0.6f) on = false;
            stick->held[i] = on;
            if (on) source[BUTTON_UP + i] = true;
        }
    }
    if (c->leftStick != STICK_ANALOG || c->keyboard) axes[0] = axes[1] = 0.0f;
    else {
        axes[0] = controlsDeadzone(axes[0], c->deadzone);
        axes[1] = controlsDeadzone(axes[1], c->deadzone);
    }
    axes[2] = c->rightStick ? controlsDeadzone(axes[2], c->deadzone) : 0.0f;
    axes[3] = c->rightStick ? controlsDeadzone(axes[3], c->deadzone) : 0.0f;

    memset(out, 0, sizeof(bool) * CONTROLS_BUTTONS);
    for (int i = 0; i < CONTROLS_BUTTONS; i++)
        if (source[i] && c->map[i] >= 0) out[c->map[i]] = true;
}

// The keys held down, given the buttons the game would receive. keys has 256 entries, indexed by key code.
static inline void Controls_keysHeld(const ControlsConfig* c, const bool* buttons, bool* keys) {
    memset(keys, 0, 256 * sizeof(bool));
    for (int i = 0; i < CONTROLS_BUTTONS; i++)
        if (buttons[i] && c->key[i] > 0 && c->key[i] < 256) keys[c->key[i]] = true;
}

#endif
