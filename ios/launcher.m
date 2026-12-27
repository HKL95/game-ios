// The screen shown before the game, after NX2Apple's: a Play button and the settings kept in Documents/env.txt
#import <GameController/GameController.h>
#import <UIKit/UIKit.h>

#include "controls.h"
#include "launcher.h"

static NSString* g_folder;
static NSString* g_env;

static NSString* envPath(void) { return [g_folder stringByAppendingPathComponent:@"env.txt"]; }

// What the converter chose for this game, packed into the app. Empty when it chose nothing.
static NSString* gameDefaults(void) {
    NSString* file = [NSBundle.mainBundle pathForResource:@"gamedefaults" ofType:@"env"];
    NSString* text = file ? [NSString stringWithContentsOfFile:file encoding:NSUTF8StringEncoding error:NULL] : nil;
    return text ?: @"";
}

static NSString* defaultEnv(void) {
    char* text = Controls_defaultEnv(gameDefaults().UTF8String);
    NSString* result = text ? [NSString stringWithUTF8String:text] : nil;
    free(text);
    return result ?: @(CONTROLS_DEFAULT_ENV);
}

static void useEnv(NSString* text) {
    g_env = [text copy];
    // env.txt comes first so it wins; the game's choices fill whatever it leaves out
    Controls_parse(&iosControls, [NSString stringWithFormat:@"%@\n%@", g_env, gameDefaults()].UTF8String);
}

static void saveEnv(NSString* text) {
    useEnv(text);
    [g_env writeToFile:envPath() atomically:YES encoding:NSUTF8StringEncoding error:NULL];
}

static void setValue(NSString* key, NSString* value) {
    char* updated = Controls_setValue(g_env.UTF8String, key.UTF8String, value.UTF8String);
    if (!updated) return;
    saveEnv([NSString stringWithUTF8String:updated]);
    free(updated);
}

// MARK: - env.txt editor

@interface MMXEnvEditor : UIViewController
@property(nonatomic, copy) void (^saved)(void);
@end

@implementation MMXEnvEditor {
    UITextView* _text;
}

- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"env.txt";
    self.view.backgroundColor = UIColor.systemBackgroundColor;
    _text = [[UITextView alloc] initWithFrame:self.view.bounds];
    _text.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    _text.font = [UIFont monospacedSystemFontOfSize:14 weight:UIFontWeightRegular];
    // What is typed is what is saved: no curly quotes, long dashes or capitals
    _text.autocapitalizationType = UITextAutocapitalizationTypeNone;
    _text.autocorrectionType = UITextAutocorrectionTypeNo;
    _text.smartQuotesType = UITextSmartQuotesTypeNo;
    _text.smartDashesType = UITextSmartDashesTypeNo;
    _text.keyboardDismissMode = UIScrollViewKeyboardDismissModeInteractive;
    _text.text = g_env;
    [self.view addSubview:_text];
    self.navigationItem.rightBarButtonItem = [[UIBarButtonItem alloc] initWithBarButtonSystemItem:UIBarButtonSystemItemSave
                                                                                           target:self
                                                                                           action:@selector(save)];
}

- (void)save {
    saveEnv(_text.text);
    if (self.saved) self.saved();
    [self.navigationController popViewControllerAnimated:YES];
}

@end

// MARK: - settings screen

enum { SECTION_PLAY, SECTION_TV, SECTION_TOUCH, SECTION_STICKS, SECTION_MAPPING, SECTION_MORE, SECTION_COUNT };
static const int MAPPED[] = { BUTTON_A, BUTTON_B, BUTTON_X, BUTTON_Y, BUTTON_LB, BUTTON_RB, BUTTON_LT, BUTTON_RT,
                              BUTTON_SELECT, BUTTON_START };
#define MAPPED_COUNT 10

@interface MMXLauncher : UITableViewController
@property(nonatomic) BOOL finished;
@end

@implementation MMXLauncher

- (instancetype)init {
    return [super initWithStyle:UITableViewStyleInsetGrouped];
}

- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = [NSBundle.mainBundle objectForInfoDictionaryKey:@"CFBundleName"];
    self.navigationItem.rightBarButtonItem = [[UIBarButtonItem alloc] initWithTitle:@"Play"
                                                                              style:UIBarButtonItemStyleDone
                                                                             target:self
                                                                             action:@selector(play)];
}

- (void)play { self.finished = YES; }

- (NSInteger)numberOfSectionsInTableView:(UITableView*)tableView { return SECTION_COUNT; }

- (NSInteger)tableView:(UITableView*)tableView numberOfRowsInSection:(NSInteger)section {
    switch (section) {
        case SECTION_PLAY: return 1;
        case SECTION_TV: return 1;
        case SECTION_TOUCH: return 5;
        case SECTION_STICKS: return 3;
        case SECTION_MAPPING: return MAPPED_COUNT + 1; // the first row chooses gamepad or keyboard
        default: return 4;
    }
}

- (NSString*)tableView:(UITableView*)tableView titleForHeaderInSection:(NSInteger)section {
    switch (section) {
        case SECTION_TV: return @"TV or monitor";
        case SECTION_TOUCH: return @"On-screen buttons";
        case SECTION_STICKS: return @"Controller sticks";
        case SECTION_MAPPING: return @"Button mapping";
        case SECTION_MORE: return @"More";
        default: return nil;
    }
}

- (NSString*)tableView:(UITableView*)tableView titleForFooterInSection:(NSInteger)section {
    if (section == SECTION_TV) return @"On: the game fills the display and the phone holds the buttons. Off: the display mirrors the phone.";
    if (section == SECTION_MAPPING)
        return @"What the game receives when you press each button, on a controller or on screen. "
               "With Keyboard, the KEY_ lines in env.txt say which key each one presses.";
    if (section == SECTION_MORE)
        return @"In this app's Documents folder: these settings in env.txt, your saves in save/.";
    return nil;
}

- (UITableViewCell*)cell:(NSString*)title {
    UITableViewCell* cell = [[UITableViewCell alloc] initWithStyle:UITableViewCellStyleDefault reuseIdentifier:nil];
    cell.textLabel.text = title;
    cell.selectionStyle = UITableViewCellSelectionStyleNone;
    return cell;
}

- (UITableViewCell*)switchRow:(NSString*)title on:(bool)on changed:(void (^)(bool))changed {
    UITableViewCell* cell = [self cell:title];
    UISwitch* toggle = [[UISwitch alloc] init];
    toggle.on = on;
    [toggle addAction:[UIAction actionWithHandler:^(UIAction* action) { changed(((UISwitch*)action.sender).on); }]
        forControlEvents:UIControlEventValueChanged];
    cell.accessoryView = toggle;
    return cell;
}

- (UITableViewCell*)choiceRow:(NSString*)title key:(NSString*)key labels:(NSArray<NSString*>*)labels
                       values:(NSArray<NSString*>*)values selected:(int)selected {
    UITableViewCell* cell = [self cell:title];
    UISegmentedControl* control = [[UISegmentedControl alloc] initWithItems:labels];
    control.selectedSegmentIndex = selected;
    control.frame = CGRectMake(0, 0, 280, 32);
    [control addAction:[UIAction actionWithHandler:^(UIAction* action) {
        setValue(key, values[((UISegmentedControl*)action.sender).selectedSegmentIndex]);
    }] forControlEvents:UIControlEventValueChanged];
    cell.accessoryView = control;
    return cell;
}

- (UITableViewCell*)sliderRow:(NSString*)title key:(NSString*)key low:(float)low high:(float)high value:(float)value {
    UITableViewCell* cell = [self cell:title];
    UISlider* slider = [[UISlider alloc] initWithFrame:CGRectMake(0, 0, 280, 32)];
    slider.minimumValue = low;
    slider.maximumValue = high;
    slider.value = value;
    slider.continuous = NO;
    [slider addAction:[UIAction actionWithHandler:^(UIAction* action) {
        setValue(key, [NSString stringWithFormat:@"%.2f", ((UISlider*)action.sender).value]);
    }] forControlEvents:UIControlEventValueChanged];
    cell.accessoryView = slider;
    return cell;
}

- (UITableViewCell*)mappingRow:(int)button {
    NSString* from = @(CONTROLS_NAMES[button]);
    UITableViewCell* cell = [self cell:[NSString stringWithFormat:@"%@ button", from]];
    UIButton* picker = [UIButton buttonWithType:UIButtonTypeSystem];
    picker.frame = CGRectMake(0, 0, 140, 32);
    picker.contentHorizontalAlignment = UIControlContentHorizontalAlignmentTrailing;
    NSMutableArray<UIAction*>* actions = [NSMutableArray array];
    int current = iosControls.map[button];
    __weak MMXLauncher* weakSelf = self;
    for (int target = -1; target < CONTROLS_BUTTONS; target++) {
        NSString* name = target < 0 ? @"NONE" : @(CONTROLS_NAMES[target]);
        UIAction* action = [UIAction actionWithTitle:name image:nil identifier:nil handler:^(UIAction* chosen) {
            setValue([@"MAP_" stringByAppendingString:from], name);
            [weakSelf.tableView reloadData];
        }];
        action.state = target == current ? UIMenuElementStateOn : UIMenuElementStateOff;
        [actions addObject:action];
    }
    picker.menu = [UIMenu menuWithTitle:[NSString stringWithFormat:@"%@ sends", from] children:actions];
    picker.showsMenuAsPrimaryAction = YES;
    [picker setTitle:(current < 0 ? @"NONE" : @(CONTROLS_NAMES[current])) forState:UIControlStateNormal];
    cell.accessoryView = picker;
    return cell;
}

- (UITableViewCell*)tableView:(UITableView*)tableView cellForRowAtIndexPath:(NSIndexPath*)path {
    const ControlsConfig* c = &iosControls;
    if (path.section == SECTION_PLAY) {
        UITableViewCell* cell = [self cell:@"▶  Play"];
        cell.textLabel.textAlignment = NSTextAlignmentCenter;
        cell.textLabel.font = [UIFont systemFontOfSize:22 weight:UIFontWeightBold];
        cell.textLabel.textColor = UIColor.whiteColor;
        cell.backgroundColor = UIColor.systemBlueColor;
        cell.selectionStyle = UITableViewCellSelectionStyleDefault;
        return cell;
    }
    if (path.section == SECTION_TV)
        return [self switchRow:@"Full screen on the display" on:c->externalDisplay
                       changed:^(bool on) { setValue(@"EXTERNAL_DISPLAY", on ? @"1" : @"0"); }];
    if (path.section == SECTION_TOUCH) {
        switch (path.row) {
            case 0: return [self choiceRow:@"Show" key:@"TOUCH_CONTROLS" labels:@[@"Auto", @"Always", @"Off"]
                                    values:@[@"auto", @"always", @"off"] selected:c->touchMode];
            case 1: return [self sliderRow:@"Size" key:@"TOUCH_SIZE" low:0.7f high:1.2f value:c->touchSize];
            case 2: return [self sliderRow:@"Strength" key:@"TOUCH_OPACITY" low:0.3f high:2.5f value:c->touchOpacity];
            case 3: return [self switchRow:@"D-pad follows your thumb" on:c->floatingPad
                                   changed:^(bool on) { setValue(@"DPAD", on ? @"floating" : @"fixed"); }];
            default: return [self switchRow:@"Vibration" on:c->haptics
                                    changed:^(bool on) { setValue(@"TOUCH_HAPTICS", on ? @"1" : @"0"); }];
        }
    }
    if (path.section == SECTION_STICKS) {
        switch (path.row) {
            case 0: return [self choiceRow:@"Left stick" key:@"LEFT_STICK" labels:@[@"D-pad", @"Analog", @"Off"]
                                    values:@[@"dpad", @"analog", @"off"] selected:c->leftStick];
            case 1: return [self sliderRow:@"Dead zone" key:@"STICK_DEADZONE" low:0.1f high:0.8f value:c->deadzone];
            default: return [self switchRow:@"Right stick" on:c->rightStick
                                    changed:^(bool on) { setValue(@"RIGHT_STICK", on ? @"1" : @"0"); }];
        }
    }
    if (path.section == SECTION_MAPPING) {
        if (path.row == 0) return [self choiceRow:@"Game reads" key:@"INPUT" labels:@[@"Gamepad", @"Keyboard"]
                                           values:@[@"gamepad", @"keyboard"] selected:c->keyboard ? 1 : 0];
        return [self mappingRow:MAPPED[path.row - 1]];
    }

    if (path.row == 0) return [self switchRow:@"Show this screen at launch" on:c->launcher
                                      changed:^(bool on) { setValue(@"LAUNCHER", on ? @"1" : @"0"); }];
    UITableViewCell* cell = [self cell:path.row == 1 ? @"Edit env.txt"
                                     : path.row == 2 ? @"Share logs from last time" : @"Reset to defaults"];
    cell.selectionStyle = UITableViewCellSelectionStyleDefault;
    cell.textLabel.textColor = path.row == 3 ? UIColor.systemRedColor : UIColor.systemBlueColor;
    return cell;
}

- (void)shareLogs:(UIView*)source {
    NSMutableArray<NSURL*>* files = [NSMutableArray array];
    for (NSString* name in @[@"butterscotch.previous.log", @"env.txt"]) {
        NSString* file = [g_folder stringByAppendingPathComponent:name];
        if ([NSFileManager.defaultManager fileExistsAtPath:file]) [files addObject:[NSURL fileURLWithPath:file]];
    }
    UIActivityViewController* share = [[UIActivityViewController alloc] initWithActivityItems:files applicationActivities:nil];
    share.popoverPresentationController.sourceView = source;
    share.popoverPresentationController.sourceRect = source.bounds;
    [self presentViewController:share animated:YES completion:nil];
}

- (void)tableView:(UITableView*)tableView didSelectRowAtIndexPath:(NSIndexPath*)path {
    [tableView deselectRowAtIndexPath:path animated:YES];
    if (path.section == SECTION_PLAY) {
        [self play];
    } else if (path.section == SECTION_MORE && path.row == 1) {
        MMXEnvEditor* editor = [[MMXEnvEditor alloc] init];
        __weak MMXLauncher* weakSelf = self;
        editor.saved = ^{ [weakSelf.tableView reloadData]; };
        [self.navigationController pushViewController:editor animated:YES];
    } else if (path.section == SECTION_MORE && path.row == 2) {
        [self shareLogs:[tableView cellForRowAtIndexPath:path]];
    } else if (path.section == SECTION_MORE && path.row == 3) {
        saveEnv(defaultEnv());
        [tableView reloadData];
    }
}

@end

// MARK: - running it

static void spin(NSTimeInterval seconds) {
    @autoreleasepool {
        [NSRunLoop.currentRunLoop runMode:NSDefaultRunLoopMode beforeDate:[NSDate dateWithTimeIntervalSinceNow:seconds]];
    }
}

// The app's own window scene, or failing that any window scene there is
static UIWindowScene* phoneScene(void) {
    UIWindowScene* other = nil;
    for (UIScene* scene in UIApplication.sharedApplication.connectedScenes) {
        if (![scene isKindOfClass:UIWindowScene.class]) continue;
        if ([scene.session.role isEqualToString:UIWindowSceneSessionRoleApplication]) return (UIWindowScene*)scene;
        other = (UIWindowScene*)scene;
    }
    return other;
}

// A controller's A or menu button also starts the game, on release so the press doesn't carry into it
static void watchControllers(MMXLauncher* launcher) {
    __weak MMXLauncher* weakLauncher = launcher;
    for (GCController* controller in GCController.controllers) {
        GCControllerButtonValueChangedHandler start = launcher ? ^(GCControllerButtonInput* button, float value, BOOL pressed) {
            if (!pressed) [weakLauncher play];
        } : nil;
        controller.extendedGamepad.buttonA.pressedChangedHandler = start;
        controller.extendedGamepad.buttonMenu.pressedChangedHandler = start;
    }
}

void Launcher_run(const char* folder) {
    @autoreleasepool {
        g_folder = @(folder);
        NSString* text = [NSString stringWithContentsOfFile:envPath() encoding:NSUTF8StringEncoding error:NULL];
        if (text) useEnv(text);
        else if ([NSFileManager.defaultManager fileExistsAtPath:envPath()]) useEnv(@""); // unreadable: keep the file
        else saveEnv(defaultEnv());
        if (!iosControls.launcher) return;

        for (int i = 0; i < 40 && !phoneScene(); i++) spin(0.05);
        UIWindowScene* scene = phoneScene();
        if (!scene) { // waiting on a screen nobody can see would look like a hang
            fprintf(stderr, "Launcher: no window scene, going straight to the game\n");
            return;
        }
        UIWindow* window = [[UIWindow alloc] initWithWindowScene:scene];
        window.windowLevel = UIWindowLevelNormal + 2; // above SDL's launch screen
        window.overrideUserInterfaceStyle = UIUserInterfaceStyleDark;
        MMXLauncher* launcher = [[MMXLauncher alloc] init];
        window.rootViewController = [[UINavigationController alloc] initWithRootViewController:launcher];
        [window makeKeyAndVisible];

        id connected = [NSNotificationCenter.defaultCenter addObserverForName:GCControllerDidConnectNotification
                                                                       object:nil
                                                                        queue:NSOperationQueue.mainQueue
                                                                   usingBlock:^(NSNotification* note) { watchControllers(launcher); }];
        watchControllers(launcher);
        while (!launcher.finished) spin(0.05);
        watchControllers(nil);
        [NSNotificationCenter.defaultCenter removeObserver:connected];
        window.hidden = YES;
        window.rootViewController = nil;
    }
}
