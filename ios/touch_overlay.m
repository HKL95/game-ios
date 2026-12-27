#import <UIKit/UIKit.h>
#include <math.h>

#include "controls.h"
#include "touch_overlay.h"

// The face buttons come first and are round; the rest are small pills
static const int BUTTONS[] = { BUTTON_A, BUTTON_B, BUTTON_X, BUTTON_Y, BUTTON_LB, BUTTON_RB, BUTTON_LT, BUTTON_RT,
                              BUTTON_SELECT, BUTTON_START };
#define BUTTON_TOTAL 10
#define FACE_TOTAL 4

static TouchOverlayButtonCallback g_onButton;

// The strength setting scales how solid everything is drawn
static UIColor* ink(CGFloat white, CGFloat alpha) {
    return [UIColor colorWithWhite:white alpha:MIN(1.0, alpha * iosControls.touchOpacity)];
}

@interface BSTouchOverlayView : UIView
@end

@implementation BSTouchOverlayView {
    CGPoint _padHome, _padCenter;
    CGFloat _padRadius, _faceRadius;
    CGRect _rects[BUTTON_TOTAL];
    CAShapeLayer* _cross;
    CAShapeLayer* _arms[4]; // up, down, left, right
    CAShapeLayer* _layers[BUTTON_TOTAL];
    CATextLayer* _labels[BUTTON_TOTAL];
    UITouch* _padTouch; // the finger steering the D-pad
    UIImpactFeedbackGenerator* _haptic;
    bool _held[CONTROLS_BUTTONS];
}

- (instancetype)initWithFrame:(CGRect)frame {
    self = [super initWithFrame:frame];
    if (self) {
        self.backgroundColor = UIColor.clearColor;
        self.multipleTouchEnabled = YES;
        self.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
        _haptic = [[UIImpactFeedbackGenerator alloc] initWithStyle:UIImpactFeedbackStyleLight];
        _cross = [self makeShapeLayer:0.3];
        for (int i = 0; i < 4; i++) {
            _arms[i] = [self makeShapeLayer:0.0];
            _arms[i].fillColor = UIColor.clearColor.CGColor;
        }
        // A call, a notification or the app switcher can swallow the "finger lifted" event: let go of everything
        [NSNotificationCenter.defaultCenter addObserver:self
                                               selector:@selector(releaseAll)
                                                   name:UIApplicationWillResignActiveNotification
                                                 object:nil];
        NSArray<NSString*>* names = @[@"A", @"B", @"X", @"Y", @"LB", @"RB", @"LT", @"RT", @"SELECT", @"START"];
        NSArray<UIColor*>* tints = @[UIColor.systemGreenColor, UIColor.systemRedColor, UIColor.systemBlueColor, UIColor.systemYellowColor];
        for (int i = 0; i < BUTTON_TOTAL; i++) {
            _layers[i] = [self makeShapeLayer:(i < FACE_TOTAL ? 0.3 : 0.22)];
            if (i < FACE_TOTAL) _layers[i].strokeColor = [tints[i] colorWithAlphaComponent:MIN(1.0, 0.6 * iosControls.touchOpacity)].CGColor;
            CATextLayer* label = [CATextLayer layer];
            label.string = names[i];
            label.alignmentMode = kCAAlignmentCenter;
            label.foregroundColor = ink(1.0, i < FACE_TOTAL ? 0.7 : 0.5).CGColor;
            label.contentsScale = UIScreen.mainScreen.scale;
            [self.layer addSublayer:label];
            _labels[i] = label;
        }
    }
    return self;
}

- (CAShapeLayer*)makeShapeLayer:(CGFloat)strokeAlpha {
    CAShapeLayer* layer = [CAShapeLayer layer];
    layer.strokeColor = ink(1.0, strokeAlpha).CGColor;
    layer.fillColor = ink(0.0, 0.18).CGColor;
    layer.lineWidth = 2.0;
    [self.layer addSublayer:layer];
    return layer;
}

static CGRect circle(CGFloat x, CGFloat y, CGFloat r) { return CGRectMake(x - r, y - r, r * 2, r * 2); }

- (void)layoutSubviews {
    [super layoutSubviews];
    CGFloat width = self.bounds.size.width, height = self.bounds.size.height;
    UIEdgeInsets insets = self.safeAreaInsets;
    CGFloat unit = MIN(MIN(width, height), 480.0) * iosControls.touchSize; // thumbs don't grow with the screen
    // Sit close to the edges, in the black bars where there are any, while staying clear of the Dynamic Island
    CGFloat side = MIN(MAX(insets.left, insets.right), 50.0) + 6.0;
    CGFloat bottom = height - MAX(insets.bottom, 8.0);

    _padRadius = unit * 0.19;
    _padHome = CGPointMake(side + _padRadius + 8, bottom - _padRadius - 8);
    if (!_padTouch) _padCenter = _padHome;

    // Face buttons in the usual diamond
    CGFloat r = _faceRadius = unit * 0.085, step = r * 1.75;
    CGFloat cx = width - side - 8 - step - r, cy = bottom - 8 - step - r;
    _rects[0] = circle(cx, cy + step, r);
    _rects[1] = circle(cx + step, cy, r);
    _rects[2] = circle(cx - step, cy, r);
    _rects[3] = circle(cx, cy - step, r);

    // Shoulders and triggers above each thumb, clear of the health bar at the top; SELECT and START in the corners
    CGFloat w = unit * 0.17, h = unit * 0.085;
    CGFloat lbY = _padHome.y - _padRadius - 14 - h;
    CGFloat rbY = cy - step - r - 12 - h;
    _rects[4] = CGRectMake(side, lbY, w, h);
    _rects[5] = CGRectMake(width - side - w, rbY, w, h);
    _rects[6] = CGRectMake(side, lbY - h - 10, w, h);
    _rects[7] = CGRectMake(width - side - w, rbY - h - 10, w, h);
    CGFloat top = MAX(insets.top, 10.0);
    _rects[8] = CGRectMake(side, top, 64, 28);
    _rects[9] = CGRectMake(width - side - 64, top, 64, 28);

    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    for (int i = 0; i < BUTTON_TOTAL; i++) {
        _layers[i].path = [UIBezierPath bezierPathWithRoundedRect:_rects[i] cornerRadius:_rects[i].size.height / 2].CGPath;
        UIFont* font = [UIFont monospacedSystemFontOfSize:_rects[i].size.height * (i < FACE_TOTAL ? 0.4 : 0.42) weight:UIFontWeightBold];
        _labels[i].font = (__bridge CFTypeRef)font;
        _labels[i].fontSize = font.pointSize;
        _labels[i].frame = CGRectMake(_rects[i].origin.x, CGRectGetMidY(_rects[i]) - font.lineHeight / 2, _rects[i].size.width, font.lineHeight);
    }
    [CATransaction commit];
    [self drawPad];
}

- (void)drawPad {
    CGFloat x = _padCenter.x, y = _padCenter.y, R = _padRadius, arm = R * 0.34;
    UIBezierPath* cross = [UIBezierPath bezierPath];
    CGPoint points[] = {
        {x - arm, y - R}, {x + arm, y - R}, {x + arm, y - arm}, {x + R, y - arm}, {x + R, y + arm}, {x + arm, y + arm},
        {x + arm, y + R}, {x - arm, y + R}, {x - arm, y + arm}, {x - R, y + arm}, {x - R, y - arm}, {x - arm, y - arm}
    };
    [cross moveToPoint:points[0]];
    for (int i = 1; i < 12; i++) [cross addLineToPoint:points[i]];
    [cross closePath];

    CGRect arms[] = {
        CGRectMake(x - arm, y - R, arm * 2, R - arm), CGRectMake(x - arm, y + arm, arm * 2, R - arm),
        CGRectMake(x - R, y - arm, R - arm, arm * 2), CGRectMake(x + arm, y - arm, R - arm, arm * 2)
    };
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    _cross.path = cross.CGPath;
    for (int i = 0; i < 4; i++) _arms[i].path = [UIBezierPath bezierPathWithRect:arms[i]].CGPath;
    [CATransaction commit];
}

// The D-pad takes any finger that lands low on the left, and centres under it, so there's no need to look
- (bool)isPadStart:(CGPoint)p {
    for (int i = FACE_TOTAL; i < BUTTON_TOTAL; i++) {
        if (CGRectContainsPoint(CGRectInset(_rects[i], -8, -6), p)) return false;
    }
    return p.x < self.bounds.size.width * 0.4 && p.y > _padHome.y - _padRadius * 1.6;
}

- (void)steer:(CGPoint)p into:(bool*)pressed {
    CGFloat dx = p.x - _padCenter.x, dy = p.y - _padCenter.y;
    CGFloat dist = hypot(dx, dy);
    // A thumb that wanders off drags the pad along, so turning back answers at once
    CGFloat reach = _padRadius * 1.15;
    if (iosControls.floatingPad && dist > reach) {
        _padCenter.x += dx * (dist - reach) / dist;
        _padCenter.y += dy * (dist - reach) / dist;
        dx = p.x - _padCenter.x;
        dy = p.y - _padCenter.y;
        [self drawPad];
    }
    if (hypot(dx, dy) < _padRadius * 0.18) return;
    CGFloat angle = atan2(dy, dx);
    // Left and right are generous; up and down need a more deliberate push, so running doesn't aim or crouch by accident
    if (fabs(angle) < M_PI * 3.0 / 8.0) pressed[BUTTON_RIGHT] = true;
    if (fabs(angle) > M_PI * 5.0 / 8.0) pressed[BUTTON_LEFT] = true;
    if (fabs(angle + M_PI_2) < M_PI_4) pressed[BUTTON_UP] = true;
    if (fabs(angle - M_PI_2) < M_PI_4) pressed[BUTTON_DOWN] = true;
}

- (void)press:(CGPoint)p into:(bool*)pressed {
    // Nearest face button, plus the next one when the thumb rests between the two (dash and jump at once)
    int first = -1, second = -1;
    CGFloat firstDist = CGFLOAT_MAX, secondDist = CGFLOAT_MAX;
    for (int i = 0; i < FACE_TOTAL; i++) {
        CGFloat d = hypot(p.x - CGRectGetMidX(_rects[i]), p.y - CGRectGetMidY(_rects[i]));
        if (d < firstDist) { second = first; secondDist = firstDist; first = i; firstDist = d; }
        else if (d < secondDist) { second = i; secondDist = d; }
    }
    if (firstDist <= _faceRadius * 1.6) {
        pressed[BUTTONS[first]] = true;
        if (secondDist - firstDist < _faceRadius * 0.4) pressed[BUTTONS[second]] = true;
        return;
    }
    for (int i = FACE_TOTAL; i < BUTTON_TOTAL; i++) {
        if (CGRectContainsPoint(CGRectInset(_rects[i], -10, -6), p)) {
            pressed[BUTTONS[i]] = true;
            return;
        }
    }
}

- (void)apply:(const bool*)pressed {
    bool newPress = false;
    for (int b = 0; b < CONTROLS_BUTTONS; b++) {
        if (pressed[b] == _held[b]) continue;
        _held[b] = pressed[b];
        if (pressed[b]) newPress = true;
        if (g_onButton) g_onButton(b, pressed[b]);
    }
    if (newPress && iosControls.haptics) {
        [_haptic impactOccurred];
        [_haptic prepare];
    }
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    CGColorRef idle = ink(0.0, 0.18).CGColor;
    CGColorRef active = ink(1.0, 0.45).CGColor;
    for (int i = 0; i < BUTTON_TOTAL; i++) _layers[i].fillColor = _held[BUTTONS[i]] ? active : idle;
    const int directions[] = { BUTTON_UP, BUTTON_DOWN, BUTTON_LEFT, BUTTON_RIGHT };
    for (int i = 0; i < 4; i++) _arms[i].fillColor = _held[directions[i]] ? active : UIColor.clearColor.CGColor;
    [CATransaction commit];
}

// Rebuilds the state from every finger on screen, so sliding between buttons just works
- (void)refresh:(UIEvent*)event {
    bool pressed[CONTROLS_BUTTONS] = {0};
    for (UITouch* touch in [event touchesForView:self]) {
        if (touch.phase == UITouchPhaseEnded || touch.phase == UITouchPhaseCancelled) continue;
        CGPoint p = [touch locationInView:self];
        if (touch == _padTouch) [self steer:p into:pressed];
        else [self press:p into:pressed];
    }
    [self apply:pressed];
}

- (void)releasePad {
    _padTouch = nil;
    _padCenter = _padHome;
    [self drawPad];
}

- (void)releaseAll {
    bool pressed[CONTROLS_BUTTONS] = {0};
    [self releasePad];
    [self apply:pressed];
}

- (void)touchesBegan:(NSSet<UITouch*>*)touches withEvent:(UIEvent*)event {
    for (UITouch* touch in touches) {
        CGPoint p = [touch locationInView:self];
        if (_padTouch || ![self isPadStart:p]) continue;
        _padTouch = touch;
        // On the drawn pad, the direction counts straight away; elsewhere the pad comes to the thumb
        bool stays = !iosControls.floatingPad || hypot(p.x - _padHome.x, p.y - _padHome.y) <= _padRadius * 1.1;
        _padCenter = stays ? _padHome : p;
        [self drawPad];
    }
    [self refresh:event];
}

- (void)touchesMoved:(NSSet<UITouch*>*)touches withEvent:(UIEvent*)event { [self refresh:event]; }

- (void)touchesEnded:(NSSet<UITouch*>*)touches withEvent:(UIEvent*)event {
    if (_padTouch && [touches containsObject:_padTouch]) [self releasePad];
    [self refresh:event];
}

- (void)touchesCancelled:(NSSet<UITouch*>*)touches withEvent:(UIEvent*)event { [self touchesEnded:touches withEvent:event]; }

@end

static BSTouchOverlayView* g_overlay;

void TouchOverlay_install(void* uiWindow, TouchOverlayButtonCallback onButton) {
    g_onButton = onButton;
    UIWindow* window = (__bridge UIWindow*)uiWindow;
    UIView* host = window.rootViewController.view ?: window;
    g_overlay = [[BSTouchOverlayView alloc] initWithFrame:host.bounds];
    [host addSubview:g_overlay];
}

void TouchOverlay_setVisible(bool visible) {
    if (!g_overlay || g_overlay.hidden == !visible) return;
    if (!visible) [g_overlay releaseAll];
    g_overlay.hidden = !visible;
}

void TouchOverlay_attach(void* uiView) {
    if (!g_overlay) return;
    [g_overlay releaseAll];
    UIView* host = (__bridge UIView*)uiView;
    g_overlay.frame = host.bounds;
    [host addSubview:g_overlay];
    [g_overlay setNeedsLayout];
}

// Only quick save/load used messages, and this game doesn't have them
void TouchOverlay_showMessage(const char* message) { (void)message; }
