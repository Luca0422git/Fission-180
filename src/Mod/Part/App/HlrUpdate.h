// SPDX-License-Identifier: LGPL-2.1-or-later
// FISSION180: this file is not in FreeCAD (docs/fission180/core-patches.md #84)

#ifndef PART_HLRUPDATE_H
#define PART_HLRUPDATE_H

#include <mutex>

#include <Mod/Part/PartGlobal.h>

class HLRBRep_Algo;

namespace Part
{

/** To be held while OpenCASCADE looks for the outlines of curved faces (all of its package Contap).
 *
 * It keeps the range of the face it is at in variables of the whole program (Contap_HContTool.cxx). When two
 * views were computed at the same time these were mixed up: outlines were missing without a word, or the search
 * ended with an error and the view was empty. Nobody may wait for another thread, for Python or for the window
 * while holding it.
 *
 * kernelCall() (KernelGuard.h) goes inside, round the call of OpenCASCADE alone. Never the other way round: after
 * a crash it jumps back, past everything in between. Nobody would give the lock back, and every view after that
 * would wait for ever.
 */
PartExport std::mutex& outlineMutex();

/** HLRBRep_Algo::Update(), for any thread: finds the lines of the shapes, with the outlines of curved faces.
 *
 * Which of them are hidden is found out by HLRBRep_Algo::Hide(). That takes much longer and needs no such care.
 * A crash of OpenCASCADE in here is an exception (or an outline that is not found). See outlineMutex() before
 * calling this in a kernelCall().
 *
 * \return false if the outlines of a shape were not found: OpenCASCADE keeps that error to itself, and goes on
 * as if the shape were empty.
 */
PartExport bool updateHlr(HLRBRep_Algo& algo);

}  // namespace Part

#endif  // PART_HLRUPDATE_H
