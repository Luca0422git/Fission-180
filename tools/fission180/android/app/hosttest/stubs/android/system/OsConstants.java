// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 (W4b): host-test stand-in for Android's class of the same name.
package android.system;

public final class OsConstants
{
    public static boolean S_ISLNK(int mode)
    {
        return (mode & 0170000) == 0120000;
    }
}
