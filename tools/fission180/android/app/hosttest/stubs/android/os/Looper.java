// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 (W4b): host-test stand-in for Android's class of the same name (the main looper only).
package android.os;

public final class Looper
{
    private static final Looper MAIN = new Looper();

    private Looper()
    {
    }

    public static Looper getMainLooper()
    {
        return MAIN;
    }
}
