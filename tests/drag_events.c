/* Drag with the left mouse button through the window system, as a hand would.

   drag_events PID X Y DX SECONDS [HZ]

   Presses at (X, Y) in global screen points, moves DX points to the right over SECONDS with HZ
   moves a second (default 120), releases and puts the cursor back. Before each event it checks
   that the topmost window under the cursor belongs to process PID and stops otherwise, so it
   never clicks into another application. Needs the Accessibility permission. Used by
   viewport_interact.py (HDC_REALDRAG=1) to time viewport updates under real mouse input. */

#include <ApplicationServices/ApplicationServices.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

static int owner_at(CGPoint p)
{
  CFArrayRef list = CGWindowListCopyWindowInfo(
      kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements, kCGNullWindowID);
  int pid = -1;
  for (CFIndex i = 0; list && i < CFArrayGetCount(list) && pid < 0; ++i) {
    CFDictionaryRef w = CFArrayGetValueAtIndex(list, i);
    int layer = 0;
    CFNumberRef n = CFDictionaryGetValue(w, kCGWindowLayer);
    if (n) {
      CFNumberGetValue(n, kCFNumberIntType, &layer);
    }
    if (layer != 0) {
      continue; /* Menu bar, dock, overlays */
    }
    CGRect r;
    CFDictionaryRef b = CFDictionaryGetValue(w, kCGWindowBounds);
    if (!b || !CGRectMakeWithDictionaryRepresentation(b, &r) || !CGRectContainsPoint(r, p)) {
      continue;
    }
    CFNumberRef o = CFDictionaryGetValue(w, kCGWindowOwnerPID);
    if (o) {
      CFNumberGetValue(o, kCFNumberIntType, &pid);
    }
  }
  if (list) {
    CFRelease(list);
  }
  return pid;
}

/* For diagnosis: the bounds of the on-screen windows of a process */
static void list_windows(int pid)
{
  CFArrayRef list = CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly, kCGNullWindowID);
  for (CFIndex i = 0; list && i < CFArrayGetCount(list); ++i) {
    CFDictionaryRef w = CFArrayGetValueAtIndex(list, i);
    int owner = -1, layer = 0;
    CFNumberRef o = CFDictionaryGetValue(w, kCGWindowOwnerPID);
    CFNumberRef n = CFDictionaryGetValue(w, kCGWindowLayer);
    if (o) {
      CFNumberGetValue(o, kCFNumberIntType, &owner);
    }
    if (n) {
      CFNumberGetValue(n, kCFNumberIntType, &layer);
    }
    CGRect r = CGRectZero;
    CFDictionaryRef b = CFDictionaryGetValue(w, kCGWindowBounds);
    if (b) {
      CGRectMakeWithDictionaryRepresentation(b, &r);
    }
    if (owner == pid || i < 4) {
      fprintf(stderr,
              "  window %ld pid %d layer %d at %.0f %.0f size %.0f %.0f\n",
              (long)i,
              owner,
              layer,
              r.origin.x,
              r.origin.y,
              r.size.width,
              r.size.height);
    }
  }
  if (list) {
    CFRelease(list);
  }
}

static void post(CGEventType type, CGPoint p)
{
  CGEventRef e = CGEventCreateMouseEvent(NULL, type, p, kCGMouseButtonLeft);
  CGEventPost(kCGHIDEventTap, e);
  CFRelease(e);
}

int main(int argc, char **argv)
{
  if (argc < 6) {
    fprintf(stderr, "usage: drag_events PID X Y DX SECONDS [HZ]\n");
    return 2;
  }
  if (!AXIsProcessTrusted()) {
    fprintf(stderr, "drag_events: no Accessibility permission\n");
    return 3;
  }
  const int pid = atoi(argv[1]);
  const CGPoint start = CGPointMake(atof(argv[2]), atof(argv[3]));
  const double dx = atof(argv[4]), seconds = atof(argv[5]);
  const double hz = argc > 6 ? atof(argv[6]) : 120.0;

  CGEventRef now = CGEventCreate(NULL);
  const CGPoint home = CGEventGetLocation(now);
  CFRelease(now);

  if (owner_at(start) != pid) {
    fprintf(stderr,
            "drag_events: the window at %.0f %.0f belongs to process %d, not %d\n",
            start.x,
            start.y,
            owner_at(start),
            pid);
    list_windows(pid);
    return 4;
  }
  post(kCGEventMouseMoved, start);
  usleep(50000);
  post(kCGEventLeftMouseDown, start);
  const int steps = (int)(seconds * hz);
  int moved = 0;
  CGPoint p = start;
  for (int i = 1; i <= steps; ++i) {
    usleep((useconds_t)(1e6 / hz));
    p = CGPointMake(start.x + dx * i / steps, start.y);
    if (owner_at(p) != pid) {
      fprintf(stderr, "drag_events: left process %d's window, stopping\n", pid);
      break;
    }
    post(kCGEventLeftMouseDragged, p);
    ++moved;
  }
  post(kCGEventLeftMouseUp, p);
  usleep(50000);
  post(kCGEventMouseMoved, home);
  printf("drag_events: %d moves\n", moved);
  return 0;
}
