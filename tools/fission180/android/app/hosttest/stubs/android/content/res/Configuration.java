// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180: host-test stand-in for Android's class of the same name. The screen's shorter side
// in dp: -Df180.smallestDp=<n> (default 0: Android's "not known").
package android.content.res;

public final class Configuration
{
    public int smallestScreenWidthDp = Integer.getInteger("f180.smallestDp", 0);
}
