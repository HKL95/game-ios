#import <UIKit/UIKit.h>
#include <math.h>

#include "touch_overlay.h"

// Gamepad slot indices used by runner_gamepad.c
enum { PAD_A, PAD_B, PAD_X, PAD_Y, PAD_LB, PAD_RB, PAD_LT, PAD_RT, PAD_SELECT, PAD_START,
       PAD_UP = 12, PAD_DOWN, PAD_LEFT, PAD_RIGHT, PAD_COUNT = 17 };

// Round or pill buttons; the D-pad is handled separately
static const int BUTTONS[] = { PAD_A, PAD_B, PAD_X, PAD_Y, PAD_LB, PAD_RB, PAD_LT, PAD_RT, PAD_SELECT, PAD_START };
#define BUTTON_TOTAL 10

static TouchOverlayButtonCallback g_onButton;

@interface BSTouchOverlayView : UIView
@end

@implementation BSTouchOverlayView {
    CGPoint _dpadCenter;
    CGFloat _dpadRadius;
    CGRect _rects[BUTTON_TOTAL];
    CAShapeLayer* _dpad;
    CAShapeLayer* _layers[BUTTON_TOTAL];
    CATextLayer* _labels[BUTTON_TOTAL];
    bool _held[PAD_COUNT];
}

- (instancetype)initWithFrame:(CGRect)frame {
    self = [super initWithFrame:frame];
    if (self) {
        self.backgroundColor = UIColor.clearColor;
        self.multipleTouchEnabled = YES;
        self.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
        _dpad = [self makeShapeLayer];
        NSArray<NSString*>* names = @[@"A", @"B", @"X", @"Y", @"LB", @"RB", @"LT", @"RT", @"SELECT", @"START"];
        for (int i = 0; i < BUTTON_TOTAL; i++) {
            _layers[i] = [self makeShapeLayer];
            CATextLayer* label = [CATextLayer layer];
            label.string = names[i];
            label.alignmentMode = kCAAlignmentCenter;
            label.foregroundColor = [UIColor colorWithWhite:1.0 alpha:0.7].CGColor;
            label.contentsScale = UIScreen.mainScreen.scale;
            [self.layer addSublayer:label];
            _labels[i] = label;
        }
    }
    return self;
}

- (CAShapeLayer*)makeShapeLayer {
    CAShapeLayer* layer = [CAShapeLayer layer];
    layer.strokeColor = [UIColor colorWithWhite:1.0 alpha:0.35].CGColor;
    layer.fillColor = [UIColor colorWithWhite:0.0 alpha:0.2].CGColor;
    layer.lineWidth = 2.0;
    [self.layer addSublayer:layer];
    return layer;
}

static CGRect circle(CGFloat x, CGFloat y, CGFloat r) { return CGRectMake(x - r, y - r, r * 2, r * 2); }

- (void)layoutSubviews {
    [super layoutSubviews];
    CGRect safe = UIEdgeInsetsInsetRect(self.bounds, self.safeAreaInsets);
    CGFloat unit = MIN(safe.size.width, safe.size.height);
    CGFloat margin = unit * 0.05;
    CGFloat left = CGRectGetMinX(safe), right = CGRectGetMaxX(safe);
    CGFloat top = CGRectGetMinY(safe), bottom = CGRectGetMaxY(safe);

    _dpadRadius = unit * 0.17;
    _dpadCenter = CGPointMake(left + margin + _dpadRadius, bottom - margin - _dpadRadius);

    // Face buttons in the usual diamond
    CGFloat r = unit * 0.07, step = r * 1.7;
    CGFloat cx = right - margin - step - r, cy = bottom - margin - step - r;
    _rects[0] = circle(cx, cy + step, r);
    _rects[1] = circle(cx + step, cy, r);
    _rects[2] = circle(cx - step, cy, r);
    _rects[3] = circle(cx, cy - step, r);

    // Shoulders and triggers stacked in the top corners
    CGFloat w = unit * 0.2, h = unit * 0.09;
    CGFloat lbY = top + margin + h * 1.3;
    _rects[4] = CGRectMake(left + margin, lbY, w, h);
    _rects[5] = CGRectMake(right - margin - w, lbY, w, h);
    _rects[6] = CGRectMake(left + margin, top + margin, w, h);
    _rects[7] = CGRectMake(right - margin - w, top + margin, w, h);
    _rects[8] = CGRectMake(CGRectGetMidX(safe) - w - margin / 2, top + margin / 2, w, h * 0.7);
    _rects[9] = CGRectMake(CGRectGetMidX(safe) + margin / 2, top + margin / 2, w, h * 0.7);

    [CATransaction begin];
    [CATransaction setDisableActions:YES];

    CGFloat arm = _dpadRadius * 0.34;
    UIBezierPath* cross = [UIBezierPath bezierPathWithRect:CGRectMake(_dpadCenter.x - arm, _dpadCenter.y - _dpadRadius, arm * 2, _dpadRadius * 2)];
    [cross appendPath:[UIBezierPath bezierPathWithRect:CGRectMake(_dpadCenter.x - _dpadRadius, _dpadCenter.y - arm, _dpadRadius * 2, arm * 2)]];
    _dpad.path = cross.CGPath;

    for (int i = 0; i < BUTTON_TOTAL; i++) {
        _layers[i].path = [UIBezierPath bezierPathWithRoundedRect:_rects[i] cornerRadius:_rects[i].size.height / 2].CGPath;
        UIFont* font = [UIFont monospacedSystemFontOfSize:_rects[i].size.height * 0.45 weight:UIFontWeightBold];
        _labels[i].font = (__bridge CFTypeRef)font;
        _labels[i].fontSize = font.pointSize;
        _labels[i].frame = CGRectMake(_rects[i].origin.x, CGRectGetMidY(_rects[i]) - font.lineHeight / 2, _rects[i].size.width, font.lineHeight);
    }
    [CATransaction commit];
}

- (void)collect:(CGPoint)p into:(bool*)pressed {
    CGFloat dx = p.x - _dpadCenter.x, dy = p.y - _dpadCenter.y;
    CGFloat dist = hypot(dx, dy);
    if (dist <= _dpadRadius * 1.4) {
        if (dist < _dpadRadius * 0.2) return;
        CGFloat angle = atan2(dy, dx);
        const CGFloat reach = M_PI * 3.0 / 8.0; // diagonals press two directions
        if (fabs(angle) < reach) pressed[PAD_RIGHT] = true;
        if (fabs(angle) > M_PI - reach) pressed[PAD_LEFT] = true;
        if (fabs(angle + M_PI_2) < reach) pressed[PAD_UP] = true;
        if (fabs(angle - M_PI_2) < reach) pressed[PAD_DOWN] = true;
        return;
    }
    for (int i = 0; i < BUTTON_TOTAL; i++) {
        if (CGRectContainsPoint(CGRectInset(_rects[i], -8, -8), p)) {
            pressed[BUTTONS[i]] = true;
            return;
        }
    }
}

- (void)apply:(const bool*)pressed {
    for (int b = 0; b < PAD_COUNT; b++) {
        if (pressed[b] == _held[b]) continue;
        _held[b] = pressed[b];
        if (g_onButton) g_onButton(b, pressed[b]);
    }
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    CGColorRef idle = [UIColor colorWithWhite:0.0 alpha:0.2].CGColor;
    CGColorRef active = [UIColor colorWithWhite:1.0 alpha:0.45].CGColor;
    for (int i = 0; i < BUTTON_TOTAL; i++) _layers[i].fillColor = _held[BUTTONS[i]] ? active : idle;
    [CATransaction commit];
}

// Rebuilds the state from every touch on screen, so sliding and multi-touch just work
- (void)refresh:(UIEvent*)event {
    bool pressed[PAD_COUNT] = {0};
    for (UITouch* touch in [event touchesForView:self]) {
        if (touch.phase == UITouchPhaseEnded || touch.phase == UITouchPhaseCancelled) continue;
        [self collect:[touch locationInView:self] into:pressed];
    }
    [self apply:pressed];
}

- (void)releaseAll {
    bool pressed[PAD_COUNT] = {0};
    [self apply:pressed];
}

- (void)touchesBegan:(NSSet<UITouch*>*)touches withEvent:(UIEvent*)event { [self refresh:event]; }
- (void)touchesMoved:(NSSet<UITouch*>*)touches withEvent:(UIEvent*)event { [self refresh:event]; }
- (void)touchesEnded:(NSSet<UITouch*>*)touches withEvent:(UIEvent*)event { [self refresh:event]; }
- (void)touchesCancelled:(NSSet<UITouch*>*)touches withEvent:(UIEvent*)event { [self refresh:event]; }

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
}

// Only quick save/load used messages, and this game doesn't have them
void TouchOverlay_showMessage(const char* message) { (void)message; }
