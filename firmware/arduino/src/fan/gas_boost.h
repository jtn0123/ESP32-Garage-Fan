#pragma once
// The gas boost: in auto mode, bad air forces at least a chosen fan speed.
//
// Two triggers with a latch each, because they mean different things and clear
// at different rates. VOC is fumes in general, on a scale that recentres on
// this garage's own average. NOx is combustion -- the car -- and sits at 1
// until an engine runs. One shared latch would have kept a NOx run going until
// the VOC index also fell to its release point, which it may never have left.
//
// Split from control.cpp, which owns the thermostat this layers under.

#include <Preferences.h>

namespace gas_boost {

void restore(Preferences* prefs);

/** One 30 s auto tick: the speed to hold at least, 0 when the air is fine. */
int tick();

/** Auto let go (or the boost was switched off): drop both latches. */
void forget();

bool on();
int speed();
/** VOC index that starts it; it stops 100 below. */
int voc_on();
/** NOx index that starts it; it stops back at normal. */
int nox_on();
/** What is holding the boost: "nox", "voc", or nullptr when it is idle. */
const char* cause();

void set_on(bool on);
void set_speed(int v);
void set_voc_on(int v);
void set_nox_on(int v);

}  // namespace gas_boost
