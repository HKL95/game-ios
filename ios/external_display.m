#import <GameController/GameController.h>
#import <UIKit/UIKit.h>
#import <objc/message.h>
#include <math.h>
#include <stdio.h>

#include "external_display.h"
#include "touch_overlay.h"

static UIWindow* g_gameWindow;          // SDL's window
static UIWindow* g_phoneWindow;         // sits behind it, and is the phone's screen while the game is on the TV
static UIWindowScene* g_phoneScene;
static UIWindowScene* g_tvScene;
static UILabel* g_phoneLabel;
static id g_accessory;
static bool g_onTV;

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

static void showOnTV(void) {
    if (!g_gameWindow || !g_tvScene || g_onTV) return;
    g_onTV = true;
    CGRect bounds = g_tvScene.coordinateSpace.bounds;
    g_gameWindow.windowScene = g_tvScene;
    // Cap the picture at 1920 across: a 4K drawable costs far more GPU time for pixel art
    resizeGameView(bounds, MIN(g_tvScene.screen.nativeScale, 1920.0 / MAX(bounds.size.width, 1.0)));
    g_gameWindow.hidden = NO;
    g_phoneWindow.windowLevel = UIWindowLevelNormal;
    [g_phoneWindow makeKeyAndVisible];
    TouchOverlay_attach((__bridge void*)g_phoneWindow.rootViewController.view);
    fprintf(stderr, "External display: game moved to it, %.0fx%.0f points\n", bounds.size.width, bounds.size.height);
}

static void showOnPhone(void) {
    if (!g_onTV) return;
    g_onTV = false;
    g_gameWindow.windowScene = g_phoneScene;
    resizeGameView(g_phoneScene.coordinateSpace.bounds, g_phoneScene.screen.nativeScale);
    g_phoneWindow.windowLevel = UIWindowLevelNormal - 1;
    [g_gameWindow makeKeyAndVisible];
    TouchOverlay_attach((__bridge void*)g_gameWindow.rootViewController.view);
    fprintf(stderr, "External display: disconnected, game back on the phone\n");
}

// Named in Info.plist and in SDL's patched app delegate
@interface MMXExternalSceneDelegate : UIResponder <UIWindowSceneDelegate>
@end

@implementation MMXExternalSceneDelegate
- (void)scene:(UIScene*)scene willConnectToSession:(UISceneSession*)session options:(UISceneConnectionOptions*)options {
    if (![scene isKindOfClass:UIWindowScene.class]) return;
    fprintf(stderr, "External display: connected\n");
    g_tvScene = (UIWindowScene*)scene;
    showOnTV();
}
- (void)sceneDidDisconnect:(UIScene*)scene {
    if (scene != g_tvScene) return;
    showOnPhone();
    g_tvScene = nil;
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
            g_accessory = ((id (*)(id, SEL, id))objc_msgSend)(controller, add, item);
            fprintf(stderr, "External display: registered\n");
        } @catch (NSException* e) {
            fprintf(stderr, "External display: registration failed: %s\n", e.reason.UTF8String);
        }
    }
}

void ExternalDisplay_install(void* uiWindow) {
    g_gameWindow = (__bridge UIWindow*)uiWindow;
    g_phoneScene = g_gameWindow.windowScene;
    if (!g_phoneScene) {
        fprintf(stderr, "External display: the game window has no scene, leaving it mirrored\n");
        return;
    }
    g_phoneWindow = [[UIWindow alloc] initWithWindowScene:g_phoneScene];
    g_phoneWindow.windowLevel = UIWindowLevelNormal - 1;
    g_phoneWindow.rootViewController = [[MMXPhoneViewController alloc] init];
    g_phoneWindow.hidden = NO;
    registerForExternalDisplay(g_phoneWindow.rootViewController);
    showOnTV(); // the display may have been plugged in before launch
}

bool ExternalDisplay_drawableSize(int32_t* outW, int32_t* outH) {
    if (!g_onTV) return false;
    UIView* view = g_gameWindow.rootViewController.view;
    *outW = (int32_t)(view.bounds.size.width * view.contentScaleFactor);
    *outH = (int32_t)(view.bounds.size.height * view.contentScaleFactor);
    return true;
}
