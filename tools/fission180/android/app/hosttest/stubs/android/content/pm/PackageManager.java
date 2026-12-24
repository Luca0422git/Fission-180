// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 (W4b): host-test stand-in for Android's class of the same name. The device has
// android.hardware.vr.headtracking (a VR headset) unless -Df180.headset=0 (a phone);
// -Df180.deviceThrows=1 makes the question throw (the activity must carry on).
package android.content.pm;

public class PackageManager
{
    public boolean hasSystemFeature(String name)
    {
        if (System.getProperty("f180.deviceThrows") != null) {
            throw new RuntimeException("stand-in: the package manager is not there");
        }
        return "android.hardware.vr.headtracking".equals(name) && !"0".equals(System.getProperty("f180.headset"));
    }
}
