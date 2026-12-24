// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 (W4b): host-test stand-in for Android's class of the same name.
package android.widget;

import android.content.Context;
import android.view.ViewGroup;

public class FrameLayout extends ViewGroup
{
    public static class LayoutParams extends ViewGroup.LayoutParams
    {
        public LayoutParams(int width, int height)
        {
            super(width, height);
        }
    }

    public FrameLayout(Context context)
    {
        super(context);
    }
}
