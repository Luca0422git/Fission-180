// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 (W4b): host-test stand-in for Android's class of the same name.
package android.system;

public final class ErrnoException extends Exception
{
    public ErrnoException(String functionName, int errno)
    {
        super(functionName + " failed: errno " + errno);
    }
}
