// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 VR view: the platform headers OpenXR's OpenGL binding needs, in the order it
// needs them. Windows: WGL (the HDC and HGLRC of Fission's 3D view). Linux: GLX (Xlib), only
// when the build found GL/glx.h (FISSION180_XR_XLIB); otherwise VR is reported as unavailable.

#pragma once

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <unknwn.h>  // (IUnknown: openxr_platform.h needs it, WIN32_LEAN_AND_MEAN leaves it out)
#include <GL/gl.h>
#define XR_USE_PLATFORM_WIN32
#define XR_USE_GRAPHICS_API_OPENGL
#define FISSION180_XR_SUPPORTED 1
#define F180_APIENTRY __stdcall
#elif defined(FISSION180_XR_XLIB)
#include <X11/Xlib.h>
#include <GL/gl.h>
#include <GL/glx.h>
#define XR_USE_PLATFORM_XLIB
#define XR_USE_GRAPHICS_API_OPENGL
#define FISSION180_XR_SUPPORTED 1
#define F180_APIENTRY
#else
#include <GL/gl.h>
#define FISSION180_XR_SUPPORTED 0
#define F180_APIENTRY
#endif

#include <openxr/openxr.h>
#include <openxr/openxr_platform.h>

// OpenGL 3.0 names that Windows' GL/gl.h (OpenGL 1.1) does not have.
#ifndef GL_FRAMEBUFFER
#define GL_FRAMEBUFFER 0x8D40
#endif
#ifndef GL_RENDERBUFFER
#define GL_RENDERBUFFER 0x8D41
#endif
#ifndef GL_COLOR_ATTACHMENT0
#define GL_COLOR_ATTACHMENT0 0x8CE0
#endif
#ifndef GL_DEPTH_STENCIL_ATTACHMENT
#define GL_DEPTH_STENCIL_ATTACHMENT 0x821A
#endif
#ifndef GL_DEPTH24_STENCIL8
#define GL_DEPTH24_STENCIL8 0x88F0
#endif
#ifndef GL_FRAMEBUFFER_COMPLETE
#define GL_FRAMEBUFFER_COMPLETE 0x8CD5
#endif
#ifndef GL_FRAMEBUFFER_BINDING
#define GL_FRAMEBUFFER_BINDING 0x8CA6
#endif
#ifndef GL_SRGB8_ALPHA8
#define GL_SRGB8_ALPHA8 0x8C43
#endif
#ifndef GL_RGBA8
#define GL_RGBA8 0x8058
#endif
#ifndef GL_FRAMEBUFFER_SRGB
#define GL_FRAMEBUFFER_SRGB 0x8DB9
#endif
