// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 (W4b): host-test stand-in for Android's class of the same name. The shared folders
// are <f180.root>/shared/<type>; all-files access is given with -Df180.allFiles=1;
// -Df180.deviceThrows=1 makes both questions throw (the activity must carry on).
package android.os;

import java.io.File;

public final class Environment
{
    public static final String DIRECTORY_DOCUMENTS = "Documents";

    public static File getExternalStoragePublicDirectory(String type)
    {
        if (System.getProperty("f180.deviceThrows") != null) {
            throw new RuntimeException("stand-in: no shared storage");
        }
        return new File(new File(System.getProperty("f180.root"), "shared"), type);
    }

    public static boolean isExternalStorageManager()
    {
        if (System.getProperty("f180.deviceThrows") != null) {
            throw new RuntimeException("stand-in: cannot tell");
        }
        return "1".equals(System.getProperty("f180.allFiles"));
    }
}
