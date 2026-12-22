#pragma once
// The long-term record: one CSV row per minute, one file per local day, kept
// for good. About 160 KB a day, 57 MB a year, on a 28 GB card.
//
// Separate from the five-minute month files, which the charts read in full for
// every range and which would be five times slower to draw at this rate. One
// file per day keeps any single download small: serving one blocks the loop.

#include "storage/minute_row.h"

namespace minute_log {

/**
 * Take one second's readings. The minute is written out when the first second
 * of the next one arrives. Nothing is kept while the clock is unset, and a
 * minute that ends with no card mounted is dropped.
 */
void add(const minute_row::Second& s);

}  // namespace minute_log
