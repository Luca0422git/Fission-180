// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 (W4b): host-test stand-in for Android's class of the same name.
package android.os;

public final class SystemClock
{
    public static long elapsedRealtime()
    {
        return System.nanoTime() / 1000000L;
    }
}
