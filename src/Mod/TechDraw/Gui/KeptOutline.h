// SPDX-License-Identifier: LGPL-2.1-or-later
// FISSION180: new file (docs/fission180/core-patches.md #63)

#ifndef TECHDRAWGUI_KEPTOUTLINE_H
#define TECHDRAWGUI_KEPTOUTLINE_H

#include <optional>

#include <QPainterPath>
#include <QPainterPathStroker>
#include <QRectF>

namespace TechDrawGui
{

/// The rectangle around a line as wide as the mouse can pick it. Qt asks each line on the sheet for
/// it several times in every repaint and at every move of the mouse, and drawing the outline to
/// measure it is most of the work; so it is kept while the line and the width are the same.
class KeptOutline
{
public:
    static QPainterPath draw(const QPainterPath& path, double width)
    {
        QPainterPathStroker stroker;
        stroker.setWidth(width);
        return stroker.createStroke(path);
    }

    const QRectF& rect(const QPainterPath& path, double width) const
    {
        // (a path shares its data with its copies: the same line is known without a look at its
        // points)
        if (!m_rect || m_width != width || m_path != path) {
            m_rect = draw(path, width).controlPointRect();
            m_width = width;
            m_path = path;
        }
        return *m_rect;
    }

private:
    mutable std::optional<QRectF> m_rect;
    mutable double m_width {0.0};
    mutable QPainterPath m_path;
};

}  // namespace TechDrawGui

#endif  // TECHDRAWGUI_KEPTOUTLINE_H
