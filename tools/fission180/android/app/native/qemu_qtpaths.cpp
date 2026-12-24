// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 on the Quest (app shell): for qemu_check.sh only, linked into native/qemu_fcprobe.c's
// program, never into the APK.
//
// Qt for Android answers two questions FreeCAD asks through Java (QJniEnvironment): the app's
// folders (QStandardPaths::writableLocation, from its Context; FreeCAD asks while it starts,
// src/App/ApplicationDirectories.cpp getStandardPaths) and the system time zone
// (QTimeZone::systemTimeZone, java.util.TimeZone; FreeCAD asks when it makes a document,
// Base::Tools::currentDateTimeString). Under qemu there is no Java VM: Qt crashed in
// QJniEnvironment::getJniEnv at both (seen with the NDK's lldb on qemu's gdb stub). The test program
// is the main executable, which the Android linker searches first for every library, so these
// definitions answer FreeCAD instead, the way Android would: folders under F180_QEMU_QT_HOME (the
// qemu check's stand-in for the app's private storage) and UTC. On the headset Qt's own answers
// are used.
#include <QByteArray>
#include <QStandardPaths>
#include <QString>
#include <QTimeZone>

#include <cstdlib>

QString QStandardPaths::writableLocation(QStandardPaths::StandardLocation type)
{
    const char* base = std::getenv("F180_QEMU_QT_HOME");
    QString root = QString::fromUtf8(base ? base : "/data/local/tmp");
    switch (type) {
        case QStandardPaths::HomeLocation:
            return root + QStringLiteral("/home");
        case QStandardPaths::TempLocation:
            return root + QStringLiteral("/tmp");
        case QStandardPaths::GenericCacheLocation:
        case QStandardPaths::CacheLocation:
            return root + QStringLiteral("/cache");
        case QStandardPaths::GenericConfigLocation:
        case QStandardPaths::ConfigLocation:
        case QStandardPaths::AppConfigLocation:
            return root + QStringLiteral("/config");
        default:
            return root + QStringLiteral("/data");
    }
}

QTimeZone QTimeZone::systemTimeZone()
{
    return QTimeZone(QTimeZone::UTC);
}

QByteArray QTimeZone::systemTimeZoneId()
{
    return QByteArrayLiteral("UTC");
}
