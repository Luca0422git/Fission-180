// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 (W4b): host-test stand-in for Android's class of the same name: children in order
// (the last one is drawn on top).
package android.view;

import android.content.Context;

import java.util.ArrayList;
import java.util.List;

public class ViewGroup extends View implements ViewParent
{
    private final List<View> m_children = new ArrayList<>();

    public static class LayoutParams
    {
        public static final int MATCH_PARENT = -1;
        public final int width, height;

        public LayoutParams(int width, int height)
        {
            this.width = width;
            this.height = height;
        }
    }

    public ViewGroup(Context context)
    {
        super(context);
    }

    public void addView(View child)
    {
        addView(child, new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT));
    }

    public void addView(View child, LayoutParams params)
    {
        touched();
        if (child.m_parent != null) {
            throw new IllegalStateException("The specified child already has a parent.");
        }
        child.m_parent = this;
        m_children.add(child);
    }

    public int getChildCount() { touched(); return m_children.size(); }
    public View getChildAt(int index) { touched(); return m_children.get(index); }

    public void bringChildToFront(View child)
    {
        touched();
        if (m_children.remove(child)) {
            m_children.add(child);
        }
    }
}
