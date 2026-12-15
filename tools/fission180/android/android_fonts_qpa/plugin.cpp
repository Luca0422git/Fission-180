// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180: Qt's Android font lookup on Linux, for tools/fission180/android/android_fonts_check.sh.
// A Qt platform with no window system (pictures only) whose font database is Qt 6.8.3's own
// QAndroidPlatformFontDatabase (src/plugins/platforms/android/qandroidplatformfontdatabase.cpp of
// the qtbase source the Android build uses, compiled unchanged next to this file), reading the
// device's fonts from $F180_ANDROID_FONT_DIR (a copy of an Android /system/fonts) instead of
// /system/fonts. Built against the Linux Qt kit's headers, loaded by the FreeCAD AppImage's Qt
// (both 6.8.3). Only Linux, only for the check: nothing here goes into Fission or the APK.
#include <qpa/qplatformintegrationplugin.h>
#include <qpa/qplatformintegration.h>
#include <qpa/qplatformscreen.h>
#include <qpa/qplatformwindow.h>
#include <qpa/qplatformbackingstore.h>
#include <qpa/qwindowsysteminterface.h>
#include <QtGui/private/qgenericunixeventdispatcher_p.h>
#include <QtGui/QImage>
#include "qandroidplatformfontdatabase.h"

QT_BEGIN_NAMESPACE

class F180AndroidFonts : public QAndroidPlatformFontDatabase
{
public:
    QString fontDir() const override { return QString::fromLocal8Bit(qgetenv("F180_ANDROID_FONT_DIR")); }
};

class F180Screen : public QPlatformScreen
{
public:
    QRect geometry() const override { return QRect(0, 0, 1600, 900); }
    int depth() const override { return 32; }
    QImage::Format format() const override { return QImage::Format_ARGB32_Premultiplied; }
};

class F180Store : public QPlatformBackingStore
{
public:
    using QPlatformBackingStore::QPlatformBackingStore;
    QPaintDevice *paintDevice() override { return &m_image; }
    void flush(QWindow *, const QRegion &, const QPoint &) override {}
    void resize(const QSize &size, const QRegion &) override
    {
        if (m_image.size() != size)
            m_image = QImage(size, QImage::Format_ARGB32_Premultiplied);
    }

private:
    QImage m_image;
};

class F180Integration : public QPlatformIntegration
{
public:
    F180Integration() { QWindowSystemInterface::handleScreenAdded(new F180Screen); }
    bool hasCapability(Capability cap) const override { return cap == ThreadedPixmaps || cap == MultipleWindows; }
    QPlatformFontDatabase *fontDatabase() const override { return &m_fonts; }
    QPlatformWindow *createPlatformWindow(QWindow *window) const override { return new QPlatformWindow(window); }
    QPlatformBackingStore *createPlatformBackingStore(QWindow *window) const override { return new F180Store(window); }
    QAbstractEventDispatcher *createEventDispatcher() const override
    {
        return QtGenericUnixDispatcher::createUnixEventDispatcher();
    }

private:
    mutable F180AndroidFonts m_fonts;
};

class F180Plugin : public QPlatformIntegrationPlugin
{
    Q_OBJECT
    Q_PLUGIN_METADATA(IID QPlatformIntegrationFactoryInterface_iid FILE "f180androidfonts.json")
public:
    QPlatformIntegration *create(const QString &key, const QStringList &) override
    {
        return key.compare(QLatin1String("f180androidfonts"), Qt::CaseInsensitive) == 0 ? new F180Integration : nullptr;
    }
};

QT_END_NAMESPACE

#include "plugin.moc"
