// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 (W4b): host-test stand-in for Android's class of the same name.
package android.widget;

import android.content.Context;
import android.view.View;

public class TextView extends View
{
    private CharSequence m_text = "";
    public int color;
    public float size;

    public TextView(Context context)
    {
        super(context);
    }

    public void setText(CharSequence text) { touched(); m_text = text; }
    public CharSequence getText() { touched(); return m_text; }
    public void setTextColor(int color) { touched(); this.color = color; }
    public void setTextSize(float size) { touched(); this.size = size; }
}
