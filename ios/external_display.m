#import <GameController/GameController.h>
#import <UIKit/UIKit.h>
#import <objc/message.h>
#include <math.h>
#include <stdio.h>

#include "controls.h"
#include "external_display.h"
#include "touch_overlay.h"

static UIWindow* g_gameWindow;          // SDL's window
static UIWindow* g_phoneWindow;         // sits behind it, and is the phone's screen while the game is on the TV
static UIWindowScene* g_phoneScene;
static UIWindowScene* g_tvScene;        // the TV's scene while the game is on it, otherwise nil
static UILabel* g_phoneLabel;
static id g_accessory;
static NSMutableSet<NSString*>* g_seenScenes;

@interface MMXPhoneViewController : UIViewController
@end

@implementation MMXPhoneViewController
- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = UIColor.blackColor;
    g_phoneLabel = [[UILabel alloc] initWithFrame:self.view.bounds];
    g_phoneLabel.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    g_phoneLabel.text = @"Playing on the external display";
    g_phoneLabel.textAlignment = NSTextAlignmentCenter;
    g_phoneLabel.textColor = [UIColor colorWithWhite:1.0 alpha:0.4];
    g_phoneLabel.hidden = YES; // only once the game really is on the TV
    [self.view addSubview:g_phoneLabel];
    // As SDL does for its own view: keep controller input going to the game while this is the focused window
    if (@available(iOS 18.0, *)) {
        GCEventInteraction* interaction = [[GCEventInteraction alloc] init];
        interaction.handledEventTypes = GCUIEventTypeGamepad;
        [self.view addInteraction:interaction];
    }
}
- (UIInterfaceOrientationMask)supportedInterfaceOrientations { return UIInterfaceOrientationMaskLandscape; }
- (BOOL)prefersStatusBarHidden { return YES; }
- (BOOL)prefersHomeIndicatorAutoHidden { return YES; }
- (UIRectEdge)preferredScreenEdgesDeferringSystemGestures { return UIRectEdgeAll; }
@end

static void resizeGameView(CGRect frame, CGFloat scale) {
    g_gameWindow.frame = frame;
    UIView* view = g_gameWindow.rootViewController.view;
    view.frame = g_gameWindow.bounds;
    view.contentScaleFactor = scale;
    [view setNeedsLayout]; // SDL reallocates the drawable from the view's size and scale
    [view layoutIfNeeded];
}

static void moveToTV(UIWindowScene* scene) {
    g_tvScene = scene;
    CGRect bounds = scene.coordinateSpace.bounds;
    g_gameWindow.windowScene = scene;
    // Cap the picture at 1920 across: a 4K drawable costs far more GPU time for pixel art
    resizeGameView(bounds, MIN(scene.screen.nativeScale, 1920.0 / MAX(bounds.size.width, 1.0)));
    g_gameWindow.hidden = NO;
    UIView* phoneView = g_phoneWindow.rootViewController.view;
    g_phoneLabel.hidden = NO;
    g_phoneWindow.windowLevel = UIWindowLevelNormal;
    [g_phoneWindow makeKeyAndVisible];
    TouchOverlay_attach((__bridge void*)phoneView);
    fprintf(stderr, "External display: game moved to it, %.0fx%.0f points\n", bounds.size.width, bounds.size.height);
}

static void moveToPhone(void) {
    g_tvScene = nil;
    g_gameWindow.windowScene = g_phoneScene;
    resizeGameView(g_phoneScene.coordinateSpace.bounds, g_phoneScene.screen.nativeScale);
    g_phoneLabel.hidden = YES;
    g_phoneWindow.windowLevel = UIWindowLevelNormal - 1;
    [g_gameWindow makeKeyAndVisible];
    TouchOverlay_attach((__bridge void*)g_gameWindow.rootViewController.view);
    fprintf(stderr, "External display: gone, game back on the phone\n");
}

// A scene for a display of its own: never one that is on the phone's screen
static bool isTVScene(UIScene* scene) {
    return [scene isKindOfClass:UIWindowScene.class] && [scene.session.role containsString:@"ExternalDisplay"]
        && ((UIWindowScene*)scene).screen != UIScreen.mainScreen;
}

static void logNewScene(UIScene* scene) {
    NSString* identifier = scene.session.persistentIdentifier;
    if (!identifier || [g_seenScenes containsObject:identifier] || ![scene isKindOfClass:UIWindowScene.class]) return;
    [g_seenScenes addObject:identifier];
    UIWindowScene* window = (UIWindowScene*)scene;
    fprintf(stderr, "Scene: %s, %.0fx%.0f, %s screen, delegate %s\n", scene.session.role.UTF8String,
        window.coordinateSpace.bounds.size.width, window.coordinateSpace.bounds.size.height,
        window.screen == UIScreen.mainScreen ? "the phone's" : "another",
        scene.delegate ? NSStringFromClass([(NSObject*)scene.delegate class]).UTF8String : "none");
}

// Puts the game where it belongs: on a TV's scene if there is one, otherwise on the phone. Scenes are looked for rather
// than waited for, because LiveContainer on iOS 27 gets a TV scene that no delegate of ours ever hears about.
static void placeGame(UIScene* leaving) {
    if (!g_gameWindow || !g_phoneWindow) return;
    UIWindowScene* tv = nil;
    for (UIScene* scene in UIApplication.sharedApplication.connectedScenes) {
        logNewScene(scene);
        if (scene == leaving || !isTVScene(scene)) continue;
        if (scene == g_tvScene) return; // already there
        tv = (UIWindowScene*)scene;
    }
    if (!iosControls.externalDisplay) return; // EXTERNAL_DISPLAY=0: iOS mirrors the phone
    if (tv) moveToTV(tv);
    else if (g_tvScene) moveToPhone();
}

static void placeGameSoon(void) {
    dispatch_async(dispatch_get_main_queue(), ^{ placeGame(nil); });
}

// Named in Info.plist and in SDL's patched app delegate
@interface MMXExternalSceneDelegate : UIResponder <UIWindowSceneDelegate>
@end

@implementation MMXExternalSceneDelegate
- (void)scene:(UIScene*)scene willConnectToSession:(UISceneSession*)session options:(UISceneConnectionOptions*)options {
    placeGameSoon();
}
- (void)sceneDidDisconnect:(UIScene*)scene {
    placeGame(scene);
}
@end

// iOS 27 can require an app to register for the external display. Looked up at run time, so older SDKs still build.
static void registerForExternalDisplay(UIViewController* controller) {
    if (@available(iOS 16.0, *)) {
        Class accessory = NSClassFromString(@"UISceneAccessory");
        SEL make = NSSelectorFromString(@"externalNonInteractiveSceneAccessoryWithConfiguration:");
        SEL add = NSSelectorFromString(@"registerSceneAccessory:");
        if (![accessory respondsToSelector:make] || ![controller respondsToSelector:add]) {
            fprintf(stderr, "External display: no scene accessory API on this iOS version\n");
            return;
        }
        @try {
            UISceneConfiguration* config = [[UISceneConfiguration alloc] initWithName:@"TV"
                                                                          sessionRole:UIWindowSceneSessionRoleExternalDisplayNonInteractive];
            config.delegateClass = MMXExternalSceneDelegate.class;
            id item = ((id (*)(id, SEL, id))objc_msgSend)(accessory, make, config);
            g_accessory = ((id (*)(id, SEL, id))objc_msgSend)(controller, add, item); // must be kept, or it lapses
            SEL enable = NSSelectorFromString(@"setEnabled:");
            if ([g_accessory respondsToSelector:enable]) ((void (*)(id, SEL, BOOL))objc_msgSend)(g_accessory, enable, YES);
            fprintf(stderr, "External display: registered\n");
        } @catch (NSException* e) {
            fprintf(stderr, "External display: registration failed: %s\n", e.reason.UTF8String);
        }
    }
}

static void watchForDisplays(void) {
    NSNotificationCenter* center = NSNotificationCenter.defaultCenter;
    for (NSNotificationName name in @[UISceneWillConnectNotification, UISceneDidActivateNotification])
        [center addObserverForName:name object:nil queue:NSOperationQueue.mainQueue
                        usingBlock:^(NSNotification* note) { placeGameSoon(); }];
    [center addObserverForName:UISceneDidDisconnectNotification object:nil queue:NSOperationQueue.mainQueue
                    usingBlock:^(NSNotification* note) { placeGame(note.object); }];
    [center addObserverForName:UIScreenDidConnectNotification object:nil queue:NSOperationQueue.mainQueue
                    usingBlock:^(NSNotification* note) {
                        fprintf(stderr, "External display: a screen was plugged in\n");
                        placeGameSoon();
                    }];
    // Not every way a scene appears is announced, so look once a second as well
    NSTimer* timer = [NSTimer timerWithTimeInterval:1.0 repeats:YES block:^(NSTimer* t) { placeGame(nil); }];
    [NSRunLoop.mainRunLoop addTimer:timer forMode:NSRunLoopCommonModes];
}

void ExternalDisplay_install(void* uiWindow) {
    g_gameWindow = (__bridge UIWindow*)uiWindow;
    g_phoneScene = g_gameWindow.windowScene;
    if (!g_phoneScene) {
        fprintf(stderr, "External display: the game window has no scene, leaving it mirrored\n");
        return;
    }
    g_seenScenes = [NSMutableSet set];
    g_phoneWindow = [[UIWindow alloc] initWithWindowScene:g_phoneScene];
    g_phoneWindow.windowLevel = UIWindowLevelNormal - 1;
    g_phoneWindow.rootViewController = [[MMXPhoneViewController alloc] init];
    g_phoneWindow.hidden = NO;
    if (iosControls.externalDisplay) registerForExternalDisplay(g_phoneWindow.rootViewController);
    else fprintf(stderr, "External display: off in env.txt, iOS will mirror the phone\n");
    watchForDisplays();
    placeGame(nil); // the display may have been plugged in before launch
}

bool ExternalDisplay_drawableSize(int32_t* outW, int32_t* outH) {
    if (!g_tvScene) return false;
    UIView* view = g_gameWindow.rootViewController.view;
    *outW = (int32_t)(view.bounds.size.width * view.contentScaleFactor);
    *outH = (int32_t)(view.bounds.size.height * view.contentScaleFactor);
    return true;
}
